"""The speech side: voice the callers, send them through a phone line, transcribe, measure.

Vendor test tools for voice agents (for example the ElevenLabs agent simulations) check text only.
Here the callers' words are also turned into audio and back, so the errors that matter on a phone
line show up: a wrong digit in a phone number, a misheard date, a surname spelled differently.

1. Text to speech: built-in macOS voices (Polish Zosia, Ukrainian Lesya, Russian Milena, English
   Samantha and Daniel). A second speaker per language is the same voice with a different pitch
   and speed, where macOS has only one voice. Free and local; synthetic voices are cleaner than
   real callers, so the error rates here are a lower bound.
2. Phone line: 8 kHz, 300-3400 Hz band, G.711 mu-law (the codec of ordinary phone calls), light noise.
3. Speech to text: Whisper large-v3-turbo on the laptop (mlx-whisper).
4. Measures: word error rate after number normalisation, and whether names, phone numbers, dates
   and times came through exactly.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"

# (macOS voice, rate words/min, pitch factor) per language and speaker
VOICES = {
    "pl": [("Zosia", 175, 1.0), ("Zosia", 160, 0.84)],
    "uk": [("Lesya", 175, 1.0), ("Lesya", 160, 0.85)],
    "ru": [("Milena", 175, 1.0), ("Milena", 160, 0.85)],
    "en": [("Samantha", 180, 1.0), ("Daniel", 175, 1.0)],
}
AGENT_VOICE = {"pl": ("Zosia", 185, 1.06), "uk": ("Lesya", 185, 1.06), "ru": ("Milena", 185, 1.06),
               "en": ("Samantha", 185, 1.0)}


def speaker_for(key: str, lang: str) -> int:
    return int(hashlib.sha256(key.encode()).hexdigest()[:4], 16) % len(VOICES[lang])


def _run(cmd: list[str]):
    subprocess.run(cmd, check=True, capture_output=True)


def tts_say(text: str, voice: tuple[str, int, float], out_wav: Path) -> float:
    """macOS `say` -> 16 kHz mono wav. Returns seconds spent."""
    name, rate, pitch = voice
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as td:
        aiff = Path(td) / "a.aiff"
        _run(["say", "-v", name, "-r", str(rate), "-o", str(aiff), text])
        af = f"asetrate=22050*{pitch},aresample=16000,atempo={1 / pitch:.4f}" if pitch != 1.0 else "aresample=16000"
        _run([FFMPEG, "-y", "-loglevel", "error", "-i", str(aiff), "-af", af, "-ac", "1", "-ar", "16000",
              str(out_wav)])
    return time.monotonic() - t0


def phone_line(in_wav: Path, out_wav: Path, noise_db: float = -38.0, seed: int = 1) -> None:
    """Band-limit to 300-3400 Hz at 8 kHz, encode and decode G.711 mu-law, add a little noise."""
    with tempfile.TemporaryDirectory() as td:
        mu = Path(td) / "line.wav"
        _run([FFMPEG, "-y", "-loglevel", "error", "-i", str(in_wav), "-af",
              "highpass=f=300,lowpass=f=3400,aresample=8000", "-ac", "1", "-ar", "8000", "-c:a", "pcm_mulaw", str(mu)])
        amp = 10 ** (noise_db / 20)
        _run([FFMPEG, "-y", "-loglevel", "error", "-i", str(mu), "-f", "lavfi", "-i",
              f"anoisesrc=color=pink:amplitude={amp:.5f}:sample_rate=8000:seed={seed}", "-filter_complex",
              "[0:a]aresample=8000[a];[a][1:a]amix=inputs=2:duration=first:normalize=0,aresample=16000", "-ac", "1",
              "-ar", "16000", str(out_wav)])


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


class Whisper:
    """mlx-whisper on Apple silicon. Optional dependency: pip install 'clinic-voice-receptionist[asr]'."""

    def __init__(self, model: str = WHISPER_MODEL):
        import mlx_whisper  # noqa: F401

        self.model = model

    def transcribe(self, wav: Path, lang: str | None) -> tuple[str, float, str]:
        import mlx_whisper

        t0 = time.monotonic()
        res = mlx_whisper.transcribe(str(wav), path_or_hf_repo=self.model, language=lang, temperature=0.0,
                                     condition_on_previous_text=False, verbose=None)
        return (res.get("text") or "").strip(), time.monotonic() - t0, res.get("language") or ""


# ---------- measures
def words(text: str, lang: str) -> list[str]:
    """Normalised words; a run of number tokens counts as one word, so "nineteen forty-nine" (19 49),
    "1949" and "thirteen twenty" / "13:20" are the same word on both sides."""
    from .numwords import normalize

    out: list[str] = []
    for tok in normalize(text, lang).split():
        if tok.isdigit() and out and out[-1].isdigit():
            out[-1] += tok
        else:
            out.append(tok)
    return out


def wer(ref: list[str], hyp: list[str]) -> tuple[int, int]:
    """(edit distance in words, reference length)."""
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1], len(ref)


def _digits(text: str, lang: str) -> list[str]:
    """Number tokens for the entity check. Written forms of the same time count the same:
    "16.00" / "16:00" = "szesnastej" (16), "1.40pm" = "1:40 PM"."""
    from .numwords import numbers

    text = re.sub(r"(?<=\d)(?=[^\W\d_])", " ", text)                       # 40pm -> 40 pm
    text = re.sub(r"\b(\d{1,2})[:.]00\b", r"\1", text)                     # 16.00 -> 16
    return numbers(text, lang)


def entity_checks(truth: str, hyp: str, lang: str, facts: dict) -> dict:
    """Did the names, numbers (dates, times, phone digits) of the caller's words survive the line and ASR?"""
    from .textnorm import name_close, plain

    out = {}
    tn, hn = _digits(truth, lang), _digits(hyp, lang)
    if tn:
        # compared as one digit sequence: "19 49" and "1949", "8:45" and "845" are the same digits
        out["numbers"] = "".join(tn) == "".join(hn)
    phone = facts.get("phone_digits")
    if phone and phone[:3] in "".join(tn) and len("".join(tn)) >= 6:
        out["phone"] = "".join(tn) == "".join(hn)
    for key in ("last_name", "first_name"):
        name = facts.get(key)
        if not name:
            continue
        tw = plain(truth).split()
        if any(name_close(w, name) for w in tw):
            hw = plain(hyp).split()
            out[key] = any(name_close(w, name) for w in hw)
    return out
