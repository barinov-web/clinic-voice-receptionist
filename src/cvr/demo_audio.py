"""Voice the demo calls for the website: one audio file per call and a timeline for the transcript.

- The receptionist's lines are voiced by ElevenLabs (voice "Sarah", model eleven_flash_v2_5, the
  kind of fast model a live voice agent uses). The audio is made once, outside this module, and saved
  under results/demo/<call>/agent/<event>.mp3; this module only mixes it.
- The callers are voiced by macOS voices, as in the speech-recognition test.
- Pauses between turns are fixed (see GAPS), not the measured latency: the demo is for listening.
  Measured latency is on the Quality page.

The text of every line is exactly the text of the saved run.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import RESULTS_DIR, ROOT, SITE_DIR, audio, safety, world

AGENT_KINDS = ("greeting", "reply", "filler", "transfer", "emergency_script", "guard_fallback", "fallback")
GAPS = {"to_agent": 0.8, "agent_to_agent": 1.1, "to_caller": 0.6}
RATE = 24000


STREET = {"uk": "вулиця", "ru": "улица", "en": "street"}


def speakable(text: str, lang: str) -> str:
    """Text for the voice: a Polish "ul." inside a Ukrainian, Russian or English sentence is read as a
    word ("у Лілі"), so it is expanded first. The transcript keeps the original text."""
    if lang in STREET:
        text = re.sub(r"\bul\.\s*", STREET[lang] + " ", text)
    return text


def agent_lines(rec: dict) -> list[dict]:
    """The receptionist's lines that need a voice: [{"i": event index, "text", "lang", "speak"}]."""
    return [{"i": i, "text": e["text"], "lang": e.get("lang", "pl"), "speak": speakable(e["text"], e.get("lang", "pl"))}
            for i, e in enumerate(rec["events"]) if e["type"] == "agent" and e.get("kind") in AGENT_KINDS]


def _wav(src: Path, dst: Path) -> None:
    subprocess.run([audio.FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(RATE),
                    "-af", "loudnorm=I=-18:TP=-2:LRA=7", str(dst)], check=True, capture_output=True)


def _silence(dst: Path, secs: float) -> None:
    subprocess.run([audio.FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"anullsrc=r={RATE}:cl=mono", "-t", f"{secs:.3f}", str(dst)], check=True, capture_output=True)


def caller_speaker(rec: dict, lang: str) -> int:
    """Voice index for the caller: 0 for a woman, 1 for a man (audio.VOICES is ordered that way), taken from
    the patient the caller plays; unknown callers get a fixed voice from the call id."""
    from . import scenarios

    scn = next((s for s in scenarios.load() if s["id"] == rec["id"]), None)
    m = re.match(r"You are ([^\W\d_]+) ([^\W\d_-]+(?:-[^\W\d_]+)?)", scn["caller_brief"]) if scn else None
    if m:
        pats = json.loads((ROOT / "data" / "world" / "patients.json").read_text("utf-8"))
        for p in (pats if isinstance(pats, list) else pats.values()):
            if p["first_name"] == m.group(1) and p["last_name"] == m.group(2):
                return 0 if p["gender"] == "f" else 1
        if m.group(1) in world.FIRST_F + world.UA_FIRST_F + world.EN_FIRST_F:   # a new patient
            return 0
        if m.group(1) in world.FIRST_M + world.UA_FIRST_M + world.EN_FIRST_M:
            return 1
    said = " ".join(e.get("said", e["text"]) for e in rec["events"] if e["type"] == "caller").lower()
    if re.search(r"\b(chciałabym|byłam|urodziłam|mogłabym)\b", said):   # Polish past forms show the gender
        return 0
    if re.search(r"\b(chciałbym|byłem|urodziłem|mógłbym)\b", said):
        return 1
    return audio.speaker_for(rec["id"], lang)


def build_call(rec: dict, agent_dir: Path, out_mp3: Path) -> dict:
    """Mix one call. Returns the timeline {audio, duration_s, segments:[{i, t0, t1}]}."""
    parts: list[Path] = []
    segs = []
    t = 0.0
    prev = None
    last_lang = rec["lang"]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for i, e in enumerate(rec["events"]):
            if e["type"] not in ("agent", "caller"):
                continue
            if e["type"] == "agent" and e.get("kind") not in AGENT_KINDS:
                continue
            gap = 0.0 if prev is None else (GAPS["to_agent"] if e["type"] == "agent" and prev == "caller" else
                                           GAPS["agent_to_agent"] if e["type"] == "agent" else GAPS["to_caller"])
            if gap:
                s = td / f"s{i}.wav"
                _silence(s, gap)
                parts.append(s)
                t += gap
            w = td / f"e{i}.wav"
            if e["type"] == "agent":
                src = agent_dir / f"{i}.mp3"
                if not src.exists():
                    raise FileNotFoundError(f"no voiced line {src}")
                _wav(src, w)
                last_lang = e.get("lang", last_lang)
            else:
                # the language of the line, else the language the conversation is in right now
                lang = safety.guess_lang(e.get("said", e["text"])) or last_lang
                lang = lang if lang in audio.VOICES else rec["lang"]
                raw = td / f"c{i}.wav"
                audio.tts_say(e.get("said", e["text"]), audio.VOICES[lang][caller_speaker(rec, lang)], raw)
                _wav(raw, w)
            d = audio.duration(w)
            segs.append({"i": i, "t0": round(t, 2), "t1": round(t + d, 2)})
            parts.append(w)
            t += d
            prev = e["type"]
        lst = td / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts), "utf-8")
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([audio.FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-ac", "1", "-ar", str(RATE), "-c:a", "libmp3lame", "-b:a", "48k", str(out_mp3)],
                       check=True, capture_output=True)
    return {"audio": str(out_mp3.relative_to(SITE_DIR)), "duration_s": round(t, 2), "segments": segs,
            "agent_voice": "ElevenLabs Sarah, eleven_flash_v2_5", "caller_voice": "macOS say", "gaps_s": GAPS}


def build(run: str, ids: list[str]) -> list[str]:
    done = []
    for cid in ids:
        rec = json.loads((RESULTS_DIR / "runs" / run / f"{cid}.json").read_text("utf-8"))
        base = RESULTS_DIR / "demo" / cid
        tl = build_call(rec, base / "agent", SITE_DIR / "audio" / f"{cid}.mp3")
        tl["run"] = run
        (base / "timeline.json").write_text(json.dumps(tl, indent=1) + "\n", "utf-8")
        done.append(cid)
    return done
