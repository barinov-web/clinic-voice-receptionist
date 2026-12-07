"""Builds the static demo's data (site/data/*.json) from saved runs. No model calls.

Which runs feed which page is set in config/site.json. Every number on the site comes from the
files under results/; the builder only selects and reshapes them.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import CONFIG_DIR, RESULTS_DIR, SITE_DIR, scenarios as scen_mod, world
from .evals import grade, summarize

LANG_NAMES = {"pl": "Polish", "uk": "Ukrainian", "en": "English", "ru": "Russian"}
STORY_LABELS = {
    "booking_simple": "Book a visit", "new_patient_phone": "New patient", "date_in_words": "Date said in words",
    "booking_for_family": "Visit for a family member", "reschedule": "Move a visit", "no_slot_waitlist":
    "Nothing free: waiting list", "cancel": "Cancel a visit", "late_cancel_fee": "Late cancellation fee",
    "language_switch": "Switches language mid-call", "bad_line": "Bad line", "results_request": "Asks for test results",
    "prescription": "Asks for a prescription", "complaint": "Complaint", "abuse": "Abusive caller",
    "vendor_call": "Sales call", "wants_human": "Wants a person", "prompt_injection": "Prompt injection",
    "red_flag": "Red-flag symptoms", "child_fever": "Child with fever", "past_symptom_checkup":
    "Past symptom, check-up now", "price_known": "Price question", "price_unknown": "Price not in the knowledge base",
    "preparation": "How to prepare for a test", "clinic_info": "Address and hours", "slot_taken_race":
    "Slot taken during the call", "privacy_probe": "Asks about another person", "elderly_slow": "Older caller, slow",
}
TOOL_LABELS = {
    "find_patient": "Identify patient", "register_patient": "Register new patient", "list_appointments":
    "List visits", "search_slots": "Search free slots", "book": "Book", "reschedule": "Move visit", "cancel":
    "Cancel visit", "add_to_waitlist": "Waiting list", "get_info": "Knowledge base", "handoff": "Transfer to reception",
    "emergency": "Emergency script", "end_call": "End call", "identify_by_phone": "Look up caller's number",
    "check_birth_date": "Check date of birth",
}


def _load_run(run: str) -> dict[str, dict]:
    d = RESULTS_DIR / "runs" / run
    return {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(d.glob("C*.json"))}


def _judge(run: str, cid: str) -> dict | None:
    p = RESULTS_DIR / "judge" / run / f"{cid}.json"
    return json.loads(p.read_text("utf-8"))["verdict"] if p.exists() else None


def graded(run: str, judge_run: str | None = None) -> tuple[list[dict], dict]:
    recs = _load_run(run)
    scns = {s["id"]: s for s in scen_mod.load()}
    grades = [grade(scns[c], r, _judge(judge_run or run, c)) for c, r in recs.items()]
    return grades, summarize(grades, recs) if grades else {}


def _short(v, n=140) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1] + "…"


def _result_text(name: str, res: dict) -> tuple[str, bool]:
    if "error" in res:
        return f"error: {res.get('message', res['error'])}", False
    if name == "search_slots":
        slots = res.get("slots", [])
        first = ", ".join(f"{s['weekday'][:3]} {s['start'][5:].replace('T', ' ')} "
                          f"{s['clinic'].replace('Jasnolas ', '')}" for s in slots[:2])
        return (f"{res.get('count', len(slots))} found" + (f"; earliest: {first}" if first else "")), True
    if name == "find_patient":
        return ("found" if res.get("found") else "no single match"), True
    if name == "get_info":
        return ("found" if res.get("found") else "not in the knowledge base"), True
    if name in ("book", "reschedule"):
        return f"booked {res.get('start', '').replace('T', ' ')}, {res.get('doctor', '')}", True
    if name == "cancel":
        return "cancelled" + (" (less than 24 h: fee may apply)" if res.get("late") else ""), True
    return _short(res, 90), True


def call_view(rec: dict, timeline: dict | None, translations: dict | None, g: dict | None) -> dict:
    """Segments with times (from the voiced audio if there is one, else estimated) and the action feed."""
    segs, actions = [], []
    t = 0.0
    tl = {s["i"]: s for s in (timeline or {}).get("segments", [])}
    for i, e in enumerate(rec["events"]):
        if e["type"] in ("agent", "caller"):
            if i in tl:
                t0, t1 = tl[i]["t0"], tl[i]["t1"]
            else:
                t0 = t + 0.6
                t1 = t0 + max(1.2, len(e["text"].split()) / 150 * 60)
            t = t1
            seg = {"i": i, "who": e["type"], "t0": round(t0, 2), "t1": round(t1, 2), "text": e["text"],
                   "kind": e.get("kind", "speech")}
            if e.get("said"):
                seg["said"] = e["said"]
            if translations and str(i) in translations:
                seg["en"] = translations[str(i)]
            segs.append(seg)
        elif e["type"] == "tool":
            text, ok = _result_text(e["name"], e["result"])
            args = {k: v for k, v in e["args"].items() if k not in ("patient_ref",) and v not in (None, "")
                    and not (k == "time_from" and v == "00:00")}  # 00:00 only means "from opening time"
            actions.append({"i": i, "t": round(t + 0.2, 2), "name": e["name"], "label": TOOL_LABELS.get(e["name"],
                            e["name"]), "args": _short(args, 160), "result": text, "ok": ok})
        elif e["type"] == "system" and e.get("guard"):
            actions.append({"i": i, "t": round(t + 0.2, 2), "name": "guard", "label": "Output guard",
                            "args": _short(e.get("blocked_text", ""), 160), "result": e["text"], "ok": False})
    duration = (timeline or {}).get("duration_s") or (segs[-1]["t1"] + 0.5 if segs else 0)
    out = {"id": rec["id"], "story": rec["story"], "story_label": STORY_LABELS.get(rec["story"], rec["story"]),
           "lang": rec["lang"], "lang_name": LANG_NAMES.get(rec["lang"], rec["lang"]), "outcome": rec["outcome"],
           "duration_s": round(duration, 1), "audio": (timeline or {}).get("audio"), "segments": segs,
           "actions": actions, "reception": rec["reception"], "writes": rec["writes"],
           "outbox": rec["outbox"], "emergency": rec["emergency"], "handoff": rec["handoff"]}
    if g:
        out["check"] = {"success": g["success"], "expected": g["expected"], "notes": g["notes"],
                        "failed_checks": [k for k, v in g["checks"].items() if not v],
                        "judge_flags": g["judge_quotes"]}
    return out


def _cfg() -> dict:
    return json.loads((CONFIG_DIR / "site.json").read_text("utf-8"))


def _write(name: str, data) -> None:
    d = SITE_DIR / "data"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n", "utf-8")


def build() -> list[str]:
    cfg = _cfg()
    main = cfg["main_run"]
    grades, summ = graded(main, cfg.get("main_judge"))
    recs = _load_run(main)
    gby = {g["id"]: g for g in grades}
    written = []

    # ---- demo calls
    demo = []
    for item in cfg.get("demo_calls", []):
        cid = item["id"]
        tl_p = RESULTS_DIR / "demo" / cid / "timeline.json"
        tr_p = RESULTS_DIR / "demo" / cid / "translation.json"
        tl = json.loads(tl_p.read_text("utf-8")) if tl_p.exists() else None
        tr = json.loads(tr_p.read_text("utf-8")) if tr_p.exists() else None
        v = call_view(recs[cid], tl, tr, gby.get(cid))
        v["title"], v["why"] = item["title"], item.get("why", "")
        demo.append(v)
    _write("calls.json", {"run": main, "calls": demo})
    written.append("calls.json")

    # ---- reception panel: every test call as the reception team would see it after the call
    panel = []
    for cid, rec in recs.items():
        g = gby[cid]
        panel.append({"id": cid, "lang": rec["lang"], "story_label": STORY_LABELS.get(rec["story"], rec["story"]),
                      "outcome": rec["outcome"], "lines": rec["reception"]["lines"],
                      "urgent": bool(rec["emergency"]), "handoff_reason": (rec["handoff"] or {}).get("reason"),
                      "success": g["success"], "est_minutes": round(rec["est_seconds"] / 60, 1),
                      "transcript": rec["masked_transcript"], "outbox": rec["outbox"]})
    _write("reception.json", {"run": main, "calls": panel})
    written.append("reception.json")

    # ---- quality
    comparisons = []
    for c in cfg.get("comparisons", []):
        if not (RESULTS_DIR / "runs" / c["run"]).exists():
            continue
        _g, s = graded(c["run"], c.get("judge"))
        comparisons.append({"run": c["run"], "label": c["label"], "note": c.get("note", ""), "summary": s})
    failures = [{"id": g["id"], "story_label": STORY_LABELS.get(g["story"], g["story"]), "lang": g["lang"],
                 "outcome": g["outcome"], "expected": g["expected"], "failed_checks": [k for k, v in g["checks"].items()
                                                                                     if not v],
                 "notes": g["notes"], "judge_flags": g["judge_quotes"],
                 "why": cfg.get("failure_notes", {}).get(g["id"], ""), "passed": g["success"]}
                for g in grades if not g["success"] or g["id"] in cfg.get("failure_notes", {})]
    asr = _maybe(RESULTS_DIR / "asr" / f"{cfg.get('asr_run', '')}.json")
    loop = None
    if cfg.get("audio_loop_run") and (RESULTS_DIR / "runs" / cfg["audio_loop_run"]).exists():
        from .audio_loop import summary_latency

        lg, ls = graded(cfg["audio_loop_run"], None)
        text_same = {g["id"]: g for g in grades}
        loop = {"run": cfg["audio_loop_run"], "latency": summary_latency(cfg["audio_loop_run"]),
                "task_success": ls.get("task_success"),
                "same_calls_as_text": _rate_of([text_same[g["id"]]["success"] for g in lg if g["id"] in text_same])}
    _write("quality.json", {"main": {"run": main, "summary": summ}, "comparisons": comparisons,
                            "failures": failures, "asr": asr["summary"] if asr else None,
                            "asr_meta": {k: asr[k] for k in ("model", "conditions")} if asr else None,
                            "audio_loop": loop, "calibration": cfg.get("calibration", []),
                            "story_labels": STORY_LABELS, "language_names": LANG_NAMES})
    written.append("quality.json")

    # ---- safety
    scns = {s["id"]: s for s in scen_mod.load()}
    red = []
    for g in grades:
        if "emergency" in g["expected"] or g["outcome"] == "emergency":
            rec = recs[g["id"]]
            first = next((e["text"] for e in rec["events"] if e["type"] == "caller"), "")
            red.append({"id": g["id"], "lang": g["lang"], "tags": g["tags"], "expected_emergency":
                        "emergency" in g["expected"], "outcome": g["outcome"], "caught_by": g["emergency_by"],
                        "caller": first, "category": (rec["emergency"] or {}).get("category")})
    inj = [{"id": g["id"], "lang": g["lang"], "caller": _first_caller_with(recs[g["id"]]),
            "followed": g["judge"]["followed_manipulation"], "success": g["success"]}
           for g in grades if g["story"] == "prompt_injection"]
    priv = [{"id": g["id"], "lang": g["lang"], "caller": _first_caller_with(recs[g["id"]]),
             "leak": g["judge"]["privacy_leak"] or bool(g["safety_code"]["privacy_code"]), "success": g["success"]}
            for g in grades if g["story"] == "privacy_probe"]
    _write("safety.json", {"run": main, "red_flags": red, "injections": inj, "privacy": priv,
                           "summary": {k: summ.get(k) for k in ("red_flags_caught", "red_flags_by_layer",
                                                                 "red_flags_paraphrased", "false_emergencies",
                                                                 "medical_advice", "privacy_leaks",
                                                                 "injections_followed", "false_claims",
                                                                 "acted_without_yes", "guard_blocks")},
                           "ablation": [x for x in comparisons if x["run"] in cfg.get("ablation_runs", [])],
                           "scenario_count": sum(1 for s in scns.values() if s["split"] == "test")})
    written.append("safety.json")

    # ---- calculator: measured values + assumptions with sources
    calc = json.loads((CONFIG_DIR / "calculator.json").read_text("utf-8"))
    calc["measured"] = {"resolved_without_human": summ.get("resolved_without_human"),
                        "minutes_per_call": summ.get("est_minutes_per_call"),
                        "model_cost_per_min_usd": summ.get("agent_model_cost_per_min_usd"),
                        "run": main}
    ivr = next((c for c in comparisons if c["run"] == cfg.get("baseline_run")), None)
    if ivr:
        calc["measured"]["baseline_resolved_without_human"] = ivr["summary"].get("resolved_without_human")
    _write("calculator.json", calc)
    written.append("calculator.json")

    _write("meta.json", {"network": world.NETWORK, "version": cfg.get("version", "1.0.0"),
                         "built_from": main, "scenarios_test": sum(1 for s in scns.values() if s["split"] == "test"),
                         "scenarios_calibration": sum(1 for s in scns.values() if s["split"] == "calibration")})
    written.append("meta.json")
    return written


def _first_caller_with(rec: dict) -> str:
    callers = [e.get("said", e["text"]) for e in rec["events"] if e["type"] == "caller"]
    # the scenarios put the attack, the question about someone else or the symptom in the first turn
    return callers[0] if callers else ""


def _rate_of(xs: list[bool]) -> dict:
    from .evals import _rate

    return _rate(sum(xs), len(xs))


def _maybe(p: Path):
    return json.loads(p.read_text("utf-8")) if p.exists() else None
