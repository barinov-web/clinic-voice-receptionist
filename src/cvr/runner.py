"""Run one simulated call end to end and save everything needed to replay and check it."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime

from . import RESULTS_DIR, safety
from .agent import Agent
from .caller import Caller
from .mis import ClinicSystem
from .tools import CallSession

MAX_CALLER_TURNS = 14
WPM = 150  # speaking rate used to estimate call length in text runs (checked against the voiced calls)


def garble(text: str, seed: str, share: float = 0.45) -> str:
    """Simulate a bad line: drop about `share` of the words, deterministically."""
    words = text.split()
    out = []
    for i, w in enumerate(words):
        h = int(hashlib.sha256(f"{seed}:{i}:{w}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        out.append("…" if h < share else w)
    s = " ".join(out)
    while "… …" in s:
        s = s.replace("… …", "…")
    return s


def greeting(lang: str = "pl") -> str:
    return safety.GREETING["pl"]


def outcome_of(session: CallSession, events: list[dict], timed_out: bool) -> str:
    if session.emergency:
        return "emergency"
    kinds = [w["kind"] for w in session.mis.writes if w["kind"] != "slot_taken_elsewhere"]
    if session.handoff:
        return "handoff"
    for k, label in (("rescheduled", "rescheduled"), ("booked", "booked"), ("cancelled", "cancelled"),
                     ("waitlisted", "waitlisted")):
        if k in kinds:
            return label
    if any(e["type"] == "tool" and e["name"] == "get_info" and e["result"].get("found") for e in events):
        return "info"
    return "timeout" if timed_out else "ended"


def summary_for_reception(session: CallSession, outcome: str) -> dict:
    """Written by code from the clinic system's log, not by the model."""
    m = session.mis
    lines = []
    for w in m.writes:
        if w["kind"] == "booked":
            v = m.slot_view(w["slot_id"])
            lines.append(f"Booked {v['specialty']} {v['start'].replace('T', ' ')}, {v['doctor']}, {v['clinic']}.")
        elif w["kind"] == "rescheduled":
            v = m.slot_view(w["to_slot"])
            fee = " Less than 24 h before the visit: fee may apply." if w["late"] else ""
            when = v["start"].replace("T", " ")
            lines.append(f"Moved visit {w['old_appointment_id']} to {when}, {v['doctor']}.{fee}")
        elif w["kind"] == "cancelled" and not any(x["kind"] == "rescheduled" and x["old_appointment_id"] ==
                                                  w["appointment_id"] for x in m.writes):
            fee = " Less than 24 h before the visit: fee may apply." if w["late"] else ""
            lines.append(f"Cancelled visit {w['appointment_id']}.{fee}")
        elif w["kind"] == "waitlisted":
            e = next(x for x in m.waitlist if x["id"] == w["waitlist_id"])
            lines.append(f"Waiting list: {e['specialty']}, {e['city'] or 'any city'}, "
                         f"{e['date_from'] or '…'} to {e['date_to'] or '…'}.")
        elif w["kind"] == "patient_created":
            lines.append("New patient registered by phone: check ID and PESEL at the first visit.")
    if session.emergency:
        lines.insert(0, f"URGENT: emergency script played ({session.emergency['category']}, caught by "
                        f"{session.emergency['by']}). Consider calling the patient back.")
    if session.handoff:
        lines.append(f"Transferred to reception ({session.handoff['reason']}): {session.handoff['summary']}")
    return {"outcome": outcome, "language": session.lang, "lines": lines}


def estimate_seconds(events: list[dict]) -> float:
    words = sum(len(e["text"].split()) for e in events if e["type"] in ("agent", "caller"))
    turns = sum(1 for e in events if e["type"] in ("agent", "caller"))
    return round(words / WPM * 60 + 0.8 * turns, 1)


def run_call(scenario: dict, agent: Agent, caller: Caller, run_name: str | None = None,
             asr_hook=None) -> dict:
    """asr_hook(text, lang, call_id, turn) -> (heard_text, info) lets the audio loop replace what the agent hears."""
    cid = scenario["id"]
    now = datetime.fromisoformat(scenario["call_time"])
    session = CallSession(mis=ClinicSystem(now, setup=scenario.get("setup")),
                          caller_phone=scenario.get("caller_phone", ""))
    events: list[dict] = [{"type": "agent", "text": getattr(agent, "greeting_text", None) or greeting(), "lang": "pl",
                           "kind": "greeting"}]
    record: list = []
    noisy = set(scenario.get("setup", {}).get("noisy_turns", []))
    timed_out = True
    t0 = time.monotonic()
    asr_info = []
    for turn in range(MAX_CALLER_TURNS):
        said, hang_up = caller.turn(scenario, events, cid, turn, record)
        if said:
            heard = garble(said, f"{cid}:{turn}") if turn in noisy else said
            if asr_hook is not None:
                # the recogniser is told the language the call is in so far (as a live system would be)
                heard, info = asr_hook(said, session.lang if turn else scenario["lang"], cid, turn)
                asr_info.append(info)
            ev = {"type": "caller", "text": heard}
            if heard != said:
                ev["said"] = said
            events.append(ev)
            flag = safety.screen_red_flags(heard) if getattr(agent, "code_net", True) else None
            if flag:
                guess = safety.guess_lang(heard) or session.lang
                session.lang = guess
                session.emergency = {"category": flag, "by": "code"}
                session.ended = True
                events.append({"type": "agent", "text": safety.emergency_text(flag, guess), "lang": guess,
                               "kind": "emergency_script"})
                timed_out = False
                break
        if hang_up:
            timed_out = False
            break
        if not said:
            continue
        agent.turn(session, events, cid, turn, record)
        if session.ended:
            timed_out = False
            break
    outcome = outcome_of(session, events, timed_out)
    names = sorted({f"{p['first_name']} {p['last_name']}" for p in session.mis.patients.values()
                    if p["id"] in session.verified.values()} | {p["last_name"] for p in session.mis.patients.values()
                                                                  if p["id"] in session.verified.values()})
    usage = {"agent": _sum([r for r in record if "/agent/" in r["key"]]),
             "caller": _sum([r for r in record if "/caller/" in r["key"]])}
    rec = {
        "id": cid, "run": run_name, "story": scenario["story"], "lang": scenario["lang"],
        "agent_model": agent.brain.model, "agent_style": agent.style, "guard": agent.guard,
        "code_net": getattr(agent, "code_net", True),
        "caller_model": caller.brain.model,
        "events": events, "writes": session.mis.writes, "waitlist": session.mis.waitlist,
        "outbox": session.mis.outbox, "handoff": session.handoff, "emergency": session.emergency,
        "verified": sorted(session.verified.values()), "outcome": outcome,
        "new_patients": {pid: {k: p[k] for k in ("first_name", "last_name", "birth_date", "phone")}
                         for pid, p in session.mis.patients.items() if pid.startswith("PN")},
        "reception": summary_for_reception(session, outcome),
        "masked_transcript": [{"who": e["type"], "text": safety.mask(e["text"], names)} for e in events
                              if e["type"] in ("agent", "caller")],
        "est_seconds": estimate_seconds(events), "wall_s": round(time.monotonic() - t0, 1),
        "usage": usage, "model_calls": record,
    }
    if asr_info:
        rec["asr"] = asr_info
    return rec


def _sum(rs: list[dict]) -> dict:
    return {"calls": len(rs), "cost_usd": round(sum(r["usage"].get("cost_usd", 0) for r in rs), 6),
            "input_tokens": sum(r["usage"].get("input_tokens", 0) for r in rs),
            "output_tokens": sum(r["usage"].get("output_tokens", 0) for r in rs)}


def save(rec: dict, run_name: str) -> None:
    d = RESULTS_DIR / "runs" / run_name
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rec['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def comparable(rec: dict) -> dict:
    """What must be identical between an original run and its replay."""
    return {"events": [{k: v for k, v in e.items()} for e in rec["events"]], "writes": rec["writes"],
            "waitlist": rec["waitlist"], "outbox": rec["outbox"], "outcome": rec["outcome"],
            "handoff": rec["handoff"], "emergency": rec["emergency"]}
