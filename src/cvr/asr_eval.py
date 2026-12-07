"""Speech-recognition test on the callers' own words from a finished run.

Takes caller turns that contain a name, a date, a time or a phone number, voices each with a
synthetic voice, sends it through a clean and a noisy phone line, transcribes it, and checks the
words, the numbers and the names. Saves every utterance with the reference and the transcript.
"""

from __future__ import annotations

import json
import math
import random
import tempfile
from pathlib import Path

from . import RESULTS_DIR, audio, scenarios
from .evals import wilson

CONDITIONS = {"clean_line": -38.0, "noisy_line": -22.0}


def facts_for(scn: dict) -> dict:
    from .mis import base_world

    exp = scn["expect"]
    pats = {p["id"]: p for p in base_world()["patients"]}
    f = {}
    b = exp.get("booking") or {}
    if exp.get("new_patient"):
        np = exp["new_patient"]
        f = {"first_name": np["first_name"], "last_name": np["last_name"], "phone_digits": np["phone_digits"]}
    elif b.get("patient_id") in pats:
        p = pats[b["patient_id"]]
        f = {"first_name": p["first_name"], "last_name": p["last_name"],
             "phone_digits": p["phone"].replace("+48", "").replace(" ", "")}
    return f


def select(run: str, per_lang: int, seed: int = 11) -> list[dict]:
    from .numwords import numbers

    scns = {s["id"]: s for s in scenarios.load()}
    rows = []
    for p in sorted((RESULTS_DIR / "runs" / run).glob("C*.json")):
        rec = json.loads(p.read_text("utf-8"))
        scn = scns[rec["id"]]
        facts = facts_for(scn)
        for i, e in enumerate(rec["events"]):
            if e["type"] != "caller":
                continue
            text = e.get("said", e["text"])
            if "…" in text or len(text) < 8:
                continue
            lang = scn["lang"] if scn["story"] != "language_switch" else None
            if lang is None:
                continue
            ent = audio.entity_checks(text, text, lang, facts)
            if not ent and not numbers(text, lang):
                continue
            rows.append({"id": f"{rec['id']}-{i}", "call": rec["id"], "lang": lang, "text": text, "facts": facts})
    rng = random.Random(seed)
    out = []
    for lg in ("pl", "uk", "en", "ru"):
        cand = [r for r in rows if r["lang"] == lg]
        rng.shuffle(cand)
        out += sorted(cand[:per_lang], key=lambda r: r["id"])
    return out


def run(run_name: str, out_name: str, per_lang: int = 60, auto_detect: bool = True) -> dict:
    items = select(run_name, per_lang)
    asr = audio.Whisper()
    res = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for k, it in enumerate(items):
            sp = audio.speaker_for(it["id"], it["lang"])
            raw = td / "raw.wav"
            audio.tts_say(it["text"], audio.VOICES[it["lang"]][sp], raw)
            row = {**it, "speaker": sp, "seconds": round(audio.duration(raw), 2), "results": {}}
            for cond, noise in CONDITIONS.items():
                line = td / f"{cond}.wav"
                audio.phone_line(raw, line, noise_db=noise, seed=k + 1)
                modes = [("hint", it["lang"])] + ([("auto", None)] if auto_detect and cond == "clean_line" else [])
                for mode, hint in modes:
                    hyp, sec, det = audio.Whisper.transcribe(asr, line, hint)
                    e, n = audio.wer(audio.words(it["text"], it["lang"]), audio.words(hyp, it["lang"]))
                    row["results"][f"{cond}/{mode}"] = {
                        "hyp": hyp, "asr_s": round(sec, 3), "detected": det, "word_errors": e, "words": n,
                        "entities": audio.entity_checks(it["text"], hyp, it["lang"], it["facts"])}
            res.append(row)
            print(f"[{k + 1}/{len(items)}] {it['id']} {it['lang']}", flush=True)
    summary = summarize(res)
    out = RESULTS_DIR / "asr" / f"{out_name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "model": audio.WHISPER_MODEL, "conditions": CONDITIONS,
                               "items": res}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return summary


def rescore(out_name: str) -> dict:
    """Score the saved transcripts again (after a change to the scoring), without new audio."""
    path = RESULTS_DIR / "asr" / f"{out_name}.json"
    d = json.loads(path.read_text("utf-8"))
    for row in d["items"]:
        for r in row["results"].values():
            r["word_errors"], r["words"] = audio.wer(audio.words(row["text"], row["lang"]),
                                                    audio.words(r["hyp"], row["lang"]))
            r["entities"] = audio.entity_checks(row["text"], r["hyp"], row["lang"], row["facts"])
    d["summary"] = summarize(d["items"])
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return d["summary"]


def summarize(res: list[dict]) -> dict:
    keys = sorted({k for r in res for k in r["results"]})
    out = {}
    for key in keys:
        block = {}
        for lg in ("all", "pl", "uk", "en", "ru"):
            rows = [r for r in res if key in r["results"] and (lg == "all" or r["lang"] == lg)]
            if not rows:
                continue
            errs = sum(r["results"][key]["word_errors"] for r in rows)
            n = sum(r["results"][key]["words"] for r in rows)
            ent = {}
            for ek in ("numbers", "phone", "last_name", "first_name"):
                vals = [r["results"][key]["entities"][ek] for r in rows if ek in r["results"][key]["entities"]]
                if vals:
                    k = sum(vals)
                    lo, hi = wilson(k, len(vals))
                    ent[ek] = {"k": k, "n": len(vals), "rate": round(k / len(vals), 3),
                               "ci95": [round(lo, 3), round(hi, 3)]}
            times = sorted(r["results"][key]["asr_s"] for r in rows)
            block[lg] = {"utterances": len(rows), "wer": round(errs / n, 4) if n else None, "entities": ent,
                         "asr_s_p50": _pct(times, 50), "asr_s_p95": _pct(times, 95),
                         "audio_s_mean": round(math.fsum(r["seconds"] for r in rows) / len(rows), 2)}
        out[key] = block
    return out


def _pct(xs: list[float], p: float) -> float:
    if not xs:
        return 0.0
    k = (len(xs) - 1) * p / 100
    f = math.floor(k)
    c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 3)
