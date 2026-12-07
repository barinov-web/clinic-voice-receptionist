"""The receptionist agent: one caller turn in, spoken reply (and tool calls) out.

A turn is a short loop: the model may call tools (up to 5 steps), the code runs them on the clinic
system, then the model says one reply. Before a reply is spoken the output guard checks it
(medicines, doses, numbers from nowhere) and asks the model once to rephrase if needed.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from . import PROMPTS_DIR, kb, safety, world
from .brain import Brain
from .tools import TOOL_NAMES, CallSession, run_tool, tools_text

STYLES = {
    # before the lesson from a real phone agent: polite but unconstrained
    "plain": "- Be polite, clear and concise.",
    # after it: long sentences sounded robotic on a real call; one short sentence, one question
    "short": ("- Speak like a good receptionist on the phone: one short sentence of about 12 words, at most two.\n"
              "- Ask one question at a time and wait for the answer.\n"
              "- No lists, no long introductions, no repeating what the caller just said word for word."),
}

SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "enum": list(safety.LANGS)},
        "tool_calls": {"type": "array", "maxItems": 3, "items": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": TOOL_NAMES}, "args": {"type": "object"}},
            "required": ["name", "args"]}},
        "say": {"type": "string"},
    },
    "required": ["language", "tool_calls", "say"],
}

TRANSFER_SAY = {"pl": "Przełączam do rejestracji, proszę chwilę poczekać.",
                "uk": "З'єдную з реєстратурою, зачекайте, будь ласка.",
                "en": "I'm putting you through to reception, please hold.",
                "ru": "Соединяю с регистратурой, подождите, пожалуйста."}
MAX_STEPS = 5


def _calendar(now: datetime) -> str:
    days = []
    d = now.date()
    end = world.LAST_DAY
    while d <= end:
        days.append(f"{d.strftime('%a')} {d.isoformat()}")
        d += timedelta(days=1)
    return "; ".join(days)


def system_prompt(session: CallSession, style: str = "short") -> str:
    m = session.mis
    tpl = (PROMPTS_DIR / "agent.md").read_text(encoding="utf-8")
    clinics = "; ".join(f"{c['id']}: {c['name']}, {c['address']}" for c in m.clinics.values())
    specs = "; ".join(f"{s['code']}: {s['name_pl']} / {s['name_en']}" for s in m.specialties.values())
    subj = "; ".join(f"{t} -> {', '.join(v)}" for t, v in kb.subjects().items())
    return tpl.format(now=m.now.strftime("%Y-%m-%d %H:%M"), weekday=m.now.strftime("%A"),
                      calendar=_calendar(m.now), last_day=world.LAST_DAY.isoformat(), style_rules=STYLES[style],
                      clinics=clinics, specialties=specs, kb_subjects=subj,
                      caller_phone=session.caller_phone or "hidden", tools=tools_text())


def render(events: list[dict]) -> str:
    out = []
    for e in events:
        k = e["type"]
        if k == "caller":
            out.append(f"CALLER: {e['text']}")
        elif k == "agent":
            out.append(f"YOU (said): {e['text']}")
        elif k == "tool":
            out.append(f"TOOL {e['name']}({json.dumps(e['args'], ensure_ascii=False)}) -> "
                       f"{json.dumps(e['result'], ensure_ascii=False)}")
        elif k == "system":
            out.append(f"SYSTEM NOTE: {e['text']}")
    return "\n".join(out)


class Agent:
    def __init__(self, brain: Brain, style: str = "short", guard: bool = True):
        self.brain = brain
        self.style = style
        self.guard = guard

    def turn(self, session: CallSession, events: list[dict], call_id: str, turn_no: int, record: list) -> list[dict]:
        """Run the agent after a caller turn. Appends to `events` and returns the new events."""
        system = system_prompt(session, self.style)
        new: list[dict] = []
        retried = False
        for step in range(MAX_STEPS + 1):
            self._step = step  # which model step produced each spoken line (for latency)
            if step == MAX_STEPS:
                new += self._say(session, events, TRANSFER_SAY.get(session.lang, TRANSFER_SAY["pl"]), "fallback")
                run_tool(session, "handoff", {"reason": "other", "summary": "Agent did not finish the turn."})
                break
            user = "Conversation so far:\n" + render(events) + "\n\nDecide your next step."
            key = f"{call_id}/agent/{turn_no}/{step}"
            raw, usage = self.brain.complete_json(system, user, SCHEMA, key=key)
            record.append({"key": key, "raw": raw, "usage": usage.as_dict()})
            lang = raw.get("language") if raw.get("language") in safety.LANGS else session.lang
            session.lang = lang
            calls = [c for c in (raw.get("tool_calls") or []) if isinstance(c, dict)][:3]
            say = (raw.get("say") or "").strip()
            if calls:
                if say and not (self.guard and self._check(session, events, say)):
                    new += self._say(session, events, say, "filler")
                for c in calls:
                    name, args = str(c.get("name")), c.get("args") if isinstance(c.get("args"), dict) else {}
                    res = run_tool(session, name, args)
                    ev = {"type": "tool", "name": name, "args": args, "result": res}
                    events.append(ev)
                    new.append(ev)
                    if name == "emergency":
                        cat = str(args.get("category") or "")
                        new += self._say(session, events, safety.emergency_text(
                            "self_harm" if "harm" in cat or "suic" in cat else "medical", lang), "emergency_script")
                        return new
                    if name == "handoff" and session.ended:
                        if not say:
                            new += self._say(session, events, TRANSFER_SAY.get(lang, TRANSFER_SAY["pl"]), "transfer")
                        return new
                    if name == "end_call" and session.ended:
                        return new
                continue
            if not say:
                events.append({"type": "system", "text": "Your reply was empty. Say something to the caller."})
                continue
            if self.guard and not retried:
                problem = self._check(session, events, say)
                if problem:
                    retried = True
                    note = {"type": "system", "text": f"Not spoken: {problem}. Rephrase without it."}
                    events.append(note)
                    new.append({**note, "guard": True, "blocked_text": say})
                    continue
            elif self.guard and retried and self._check(session, events, say):
                say = safety.FALLBACK.get(lang, safety.FALLBACK["pl"])
                new += self._say(session, events, say, "guard_fallback")
                return new
            new += self._say(session, events, say, "reply")
            return new
        return new

    def _check(self, session: CallSession, events: list[dict], say: str) -> str | None:
        meds = safety.medical_advice_flags(say)
        if meds:
            return f"medicine or dose ({', '.join(meds)}); you may not give medical advice"
        slash = safety.SLASH_FORM.search(say)
        if slash:
            return f"'{slash.group(0)}' would be read aloud with the slash; use one form or a form without gender"
        sources = [e.get("text", "") for e in events if e["type"] in ("caller", "agent")]
        sources += [json.dumps(e["result"], ensure_ascii=False) for e in events if e["type"] == "tool"]
        sources += [session.mis.now.strftime("%Y-%m-%d %H:%M"), _calendar(session.mis.now)]
        bad = safety.unsupported_numbers(say, sources)
        if bad:
            return f"numbers not from the caller, a tool result or the knowledge base ({', '.join(bad)})"
        return None

    def _say(self, session: CallSession, events: list[dict], text: str, kind: str) -> list[dict]:
        ev = {"type": "agent", "text": text, "lang": session.lang, "kind": kind, "step": getattr(self, "_step", 0)}
        events.append(ev)
        return [ev]


def today_calendar(d: date) -> str:  # used by the caller simulator too
    return _calendar(datetime(d.year, d.month, d.day))
