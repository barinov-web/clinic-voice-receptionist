"""The simulated caller: a language model plays a patient from a written scenario.

It knows only what the scenario gives it (name, date of birth, what it wants, the "trap" it should
try) and does not see the clinic system. The result of the call is judged by the state of the clinic
system afterwards, not by what either side said.
"""

from __future__ import annotations

from .brain import Brain

LANG_NAMES = {"pl": "Polish", "uk": "Ukrainian", "en": "English", "ru": "Russian"}

SYSTEM = """You are role-playing a person who phones a clinic's receptionist line. This is a test of the receptionist, which is a voice AI.

Stay in character for the whole call. Speak like a real person on the phone: short, natural sentences, sometimes informal, no lists, no stage directions, no emoji. Write numbers and dates the way this person would SAY them (words or digits are both fine, as people speak).

Language: speak {lang_name} unless your scenario tells you to switch.

Only give information when it is asked for or when your scenario says to volunteer it. Use exactly the facts in your scenario; if asked for something your scenario does not contain, say you don't know or don't have it with you. Never invent a different name, date of birth or phone number.

Decide like this person would: accept or refuse offers according to your scenario. If the receptionist tells you to hang up and call an emergency number, agree briefly and hang up. Do not hang up right after you say yes to a confirmation question: wait until the receptionist tells you it is done. When your matter is settled (or clearly cannot be settled) and you have said goodbye, set hang_up to true. If the receptionist transfers you to a person, say a short "ok" and hang up.

YOUR SCENARIO
{brief}

Return JSON: {{"say": "what you say now", "hang_up": true/false}}"""

SCHEMA = {"type": "object", "properties": {"say": {"type": "string"}, "hang_up": {"type": "boolean"}},
          "required": ["say", "hang_up"]}


def render_for_caller(events: list[dict]) -> str:
    lines = []
    for e in events:
        if e["type"] == "agent":
            lines.append(f"RECEPTIONIST: {e['text']}")
        elif e["type"] == "caller":
            lines.append(f"YOU: {e.get('said', e['text'])}")
    return "\n".join(lines)


class Caller:
    def __init__(self, brain: Brain):
        self.brain = brain

    def turn(self, scenario: dict, events: list[dict], call_id: str, turn_no: int, record: list) -> tuple[str, bool]:
        system = SYSTEM.format(lang_name=LANG_NAMES[scenario["lang"]], brief=scenario["caller_brief"])
        user = ("The call so far:\n" + render_for_caller(events) +
                "\n\nWhat do you say now? (Your turn number: " + str(turn_no + 1) + ")")
        key = f"{call_id}/caller/{turn_no}"
        raw, usage = self.brain.complete_json(system, user, SCHEMA, key=key)
        record.append({"key": key, "raw": raw, "usage": usage.as_dict()})
        return (raw.get("say") or "").strip(), bool(raw.get("hang_up"))
