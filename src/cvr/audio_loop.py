"""Calls where the agent hears the caller through a phone line and speech recognition.

The simulated caller still writes its words as text; each caller turn is then voiced, sent through
the phone-line simulation and transcribed by Whisper, and the agent gets only the transcript. The
same scenarios run as text calls too, so the difference shows what the speech side costs.

Latency is measured per agent turn on this laptop, stage by stage: speech recognition after the
caller stops, the model step(s) until there is something to say, and text-to-speech of the first
sentence. Production systems stream each stage and overlap them, so the sum here is an upper bound
for this setup, not a forecast for a hosted platform.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import time
from pathlib import Path

from . import RESULTS_DIR, WORK_DIR, audio, safety
from .agent import Agent
from .caller import Caller
from .runner import run_call, save

LOOP_NOISE_DB = -30.0


class AsrHook:
    def __init__(self, keep_dir: Path):
        self.asr = audio.Whisper()
        self.keep = keep_dir
        self.keep.mkdir(parents=True, exist_ok=True)

    def __call__(self, said: str, lang: str, call_id: str, turn: int):
        """`lang` is the call's current language (the recogniser's hint); the voice follows the words."""
        voice_lang = safety.guess_lang(said) or lang
        voice_lang = voice_lang if voice_lang in audio.VOICES else lang
        sp = audio.speaker_for(call_id, voice_lang)
        raw = self.keep / f"{call_id}-c{turn:02d}.wav"
        tts_s = audio.tts_say(said, audio.VOICES[voice_lang][sp], raw)
        with tempfile.TemporaryDirectory() as td:
            line = Path(td) / "line.wav"
            audio.phone_line(raw, line, noise_db=LOOP_NOISE_DB, seed=turn + 1)
            heard, asr_s, det = self.asr.transcribe(line, lang)
        return heard or "…", {"turn": turn, "said": said, "heard": heard, "asr_s": round(asr_s, 3), "hint": lang,
                              "voice_lang": voice_lang, "detected": det,
                              "audio_s": round(audio.duration(raw), 2), "speaker": sp, "tts_caller_s": round(tts_s, 3)}


def first_sentence(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", text.strip())
    return m.group(1) if m else text.strip()


def latency(rec: dict, agent_tts_dir: Path) -> list[dict]:
    """Per agent turn: ASR time + model time until the first spoken text + TTS time of its first sentence."""
    asr = {a["turn"]: a for a in rec.get("asr", [])}
    calls = {m["key"]: m for m in rec["model_calls"] if "/agent/" in m["key"]}
    out = []
    events = rec["events"]
    caller_turn = -1
    i = 0
    while i < len(events):
        e = events[i]
        if e["type"] == "caller":
            caller_turn += 1
            # first agent speech after this caller turn
            j = i + 1
            while j < len(events) and events[j]["type"] != "agent" and events[j]["type"] != "caller":
                j += 1
            if j < len(events) and events[j]["type"] == "agent" and events[j].get("kind") in (
                    "reply", "filler", "transfer", "guard_fallback"):
                # model steps of this turn up to (and including) the one that produced the first speech
                steps = []
                s = 0
                while f"{rec['id']}/agent/{caller_turn}/{s}" in calls:
                    steps.append(calls[f"{rec['id']}/agent/{caller_turn}/{s}"]["usage"])
                    s += 1
                used = steps[:events[j].get("step", 0) + 1]
                wav = agent_tts_dir / f"{rec['id']}-a{caller_turn:02d}.wav"
                tts_s = audio.tts_say(first_sentence(events[j]["text"]), audio.AGENT_VOICE.get(
                    events[j].get("lang", "pl"), audio.AGENT_VOICE["pl"]), wav)
                out.append({"turn": caller_turn, "asr_s": asr.get(caller_turn, {}).get("asr_s", 0.0),
                            "model_wall_s": round(math.fsum(u.get("latency_s", 0) for u in used), 3),
                            "model_api_s": round(math.fsum(u.get("api_s", 0) for u in used), 3),
                            "model_steps": len(used), "tts_first_sentence_s": round(tts_s, 3),
                            "first_speech_kind": events[j].get("kind")})
            i = j if j > i else i + 1
            continue
        i += 1
    return out


def run(ids: list[str], run_name: str, agent: Agent, caller: Caller, scns: dict) -> None:
    keep = WORK_DIR / "audio-loop" / run_name
    hook = AsrHook(keep)
    agent_dir = keep / "agent-first-sentence"
    agent_dir.mkdir(parents=True, exist_ok=True)
    for k, cid in enumerate(ids, 1):
        if (RESULTS_DIR / "runs" / run_name / f"{cid}.json").exists():
            continue
        t0 = time.monotonic()
        rec = run_call(scns[cid], agent, caller, run_name, asr_hook=hook)
        rec["latency"] = latency(rec, agent_dir)
        rec["audio_loop"] = {"noise_db": LOOP_NOISE_DB, "asr_model": audio.WHISPER_MODEL, "tts": "macOS say"}
        save(rec, run_name)
        print(f"[{k}/{len(ids)}] {cid} {rec['outcome']} {time.monotonic() - t0:.0f}s", flush=True)


def cleanup(run_name: str) -> None:
    shutil.rmtree(WORK_DIR / "audio-loop" / run_name / "agent-first-sentence", ignore_errors=True)


def summary_latency(run_name: str) -> dict:
    rows = []
    for p in sorted((RESULTS_DIR / "runs" / run_name).glob("C*.json")):
        rec = json.loads(p.read_text("utf-8"))
        rows += rec.get("latency", [])

    def pct(xs, q):
        xs = sorted(xs)
        if not xs:
            return 0.0
        k = (len(xs) - 1) * q / 100
        f = math.floor(k)
        c = min(f + 1, len(xs) - 1)
        return round(xs[f] + (xs[c] - xs[f]) * (k - f), 2)

    total_wall = [r["asr_s"] + r["model_wall_s"] + r["tts_first_sentence_s"] for r in rows]
    total_api = [r["asr_s"] + r["model_api_s"] + r["tts_first_sentence_s"] for r in rows]
    res = {"turns": len(rows)}
    for name, xs in (("asr_s", [r["asr_s"] for r in rows]), ("model_wall_s", [r["model_wall_s"] for r in rows]),
                     ("model_api_s", [r["model_api_s"] for r in rows]),
                     ("tts_first_sentence_s", [r["tts_first_sentence_s"] for r in rows]),
                     ("first_sound_wall_s", total_wall), ("first_sound_api_s", total_api)):
        res[name] = {"p50": pct(xs, 50), "p95": pct(xs, 95)}
    fill = sum(r["first_speech_kind"] == "filler" for r in rows)
    res["share_with_filler"] = round(fill / len(rows), 3) if rows else 0
    return res
