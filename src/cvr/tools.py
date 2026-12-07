"""The agent's tools and the rules they enforce.

The model decides which tool to call; the code decides what the tool may do and return:
- no tool looks up a patient by name alone: `find_patient` needs the full name AND the date of
  birth, and answers only "found" or "not found", never details;
- visits can be listed, moved or cancelled only for a patient found this way in this call;
- tool results contain only what the agent may say to the caller (no PESEL, no e-mail, no notes).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import kb
from .mis import ClinicSystem, MISError

TOOL_SPECS = [
    ("find_patient", {"full_name": "str", "birth_date": "YYYY-MM-DD"},
     "Identify a patient by full name AND date of birth. Returns patient_ref or found=false. Never returns data."),
    ("register_patient", {"first_name": "str", "last_name": "str", "birth_date": "YYYY-MM-DD", "phone": "str"},
     "Create a record for a NEW patient (only after find_patient found nobody and the caller confirms it is a first "
     "visit). Ask for name, date of birth and a phone number. Never ask for PESEL."),
    ("list_appointments", {"patient_ref": "str"},
     "Upcoming visits of a patient identified in this call."),
    ("search_slots", {"specialty": "code", "city": "Wrocław|Kraków (optional)", "clinic_id": "optional",
                      "date_from": "YYYY-MM-DD", "date_to": "YYYY-MM-DD", "time_from": "HH:MM optional",
                      "time_to": "HH:MM optional", "doctor_language": "pl|en|uk optional"},
     "Free slots, earliest first (max 3)."),
    ("book", {"slot_id": "str", "patient_ref": "str"},
     "Book a slot. Only after the caller said yes to this exact day, time, doctor and clinic."),
    ("reschedule", {"appointment_id": "str", "new_slot_id": "str"},
     "Move a visit of the identified patient to a new slot (same kind of visit). Only after the caller said yes."),
    ("cancel", {"appointment_id": "str", "reason": "str"},
     "Cancel a visit of the identified patient. Only after the caller said yes."),
    ("add_to_waitlist", {"patient_ref": "str", "specialty": "code", "city": "optional", "date_from": "optional",
                         "date_to": "optional", "time_from": "optional", "time_to": "optional"},
     "Put the patient on the waiting list for exactly the days and hours they said they can come; they get an SMS "
     "when a matching slot frees up. Calling it again for the same patient and visit type updates the entry."),
    ("get_info", {"topic": "price|preparation|clinic|policy", "subject": "str"},
     "Look up the clinic's knowledge base. Answer only from the returned entry; if found=false, say you do not know."),
    ("handoff", {"reason": "caller_asked|not_understood|complaint|prescription|results|medical_question|"
                           "identity|out_of_scope|abuse|other", "summary": "str (one or two sentences, English)"},
     "Transfer the call to a human receptionist with a short summary. Ends your part of the call."),
    ("emergency", {"category": "str"},
     "The caller describes possibly life-threatening symptoms. The system says the fixed emergency script "
     "(call 112 or 999) and ends the call. Never describe symptoms or give advice yourself."),
    ("end_call", {}, "End the call after saying goodbye."),
]
TOOL_NAMES = [t[0] for t in TOOL_SPECS]


def tools_text() -> str:
    lines = []
    for name, args, desc in TOOL_SPECS:
        a = ", ".join(f"{k}: {v}" for k, v in args.items())
        lines.append(f"- {name}({a}): {desc}")
    return "\n".join(lines)


@dataclass
class CallSession:
    mis: ClinicSystem
    caller_phone: str = ""
    verified: dict = field(default_factory=dict)   # patient_ref -> patient id
    lang: str = "pl"
    ended: bool = False
    handoff: dict | None = None
    emergency: dict | None = None
    tool_log: list = field(default_factory=list)
    errors: int = 0

    def ref(self, pid: str) -> str:
        for r, p in self.verified.items():
            if p == pid:
                return r
        r = f"pt-{len(self.verified) + 1}"
        self.verified[r] = pid
        return r


DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME = re.compile(r"^\d{2}:\d{2}$")


def _need(args: dict, *keys):
    missing = [k for k in keys if not str(args.get(k) or "").strip()]
    if missing:
        raise MISError("missing_argument", f"missing: {', '.join(missing)}")


def _opt(args: dict, key: str, pattern: re.Pattern | None = None):
    v = args.get(key)
    if v in (None, "", "null"):
        return None
    v = str(v).strip()
    if pattern and not pattern.match(v):
        raise MISError("bad_argument", f"{key} must look like {pattern.pattern}")
    return v


def run_tool(s: CallSession, name: str, args: dict) -> dict:
    """Execute one tool call. Errors come back as {'error': code, 'message': ...}; they never raise."""
    args = args or {}
    try:
        res = _dispatch(s, name, args)
    except MISError as e:
        s.errors += 1
        res = {"error": e.code, "message": e.message}
    s.tool_log.append({"tool": name, "args": args, "result": res})
    return res


def _patient(s: CallSession, args: dict) -> str:
    ref = str(args.get("patient_ref") or "")
    if ref not in s.verified:
        raise MISError("not_identified", "identify the patient with find_patient (full name + date of birth) first")
    return s.verified[ref]


def _own_appointment(s: CallSession, aid: str) -> None:
    a = s.mis.appointments.get(aid)
    if not a or a["patient_id"] not in s.verified.values():
        raise MISError("not_identified", "this visit does not belong to a patient identified in this call")


def _dispatch(s: CallSession, name: str, args: dict) -> dict:
    m = s.mis
    if name == "find_patient":
        _need(args, "full_name", "birth_date")
        bd = _opt(args, "birth_date", DATE)
        pid = m.find_patient(str(args["full_name"]), bd)
        if pid is None:
            return {"found": False, "note": "no single patient with this name and date of birth"}
        return {"found": True, "patient_ref": s.ref(pid), "is_minor": m.is_minor(pid)}
    if name == "register_patient":
        _need(args, "first_name", "last_name", "birth_date", "phone")
        bd = _opt(args, "birth_date", DATE)
        if m.find_patient(f"{args['first_name']} {args['last_name']}", bd):
            raise MISError("already_registered", "this patient already has a record; use find_patient")
        digits = re.sub(r"\D", "", str(args["phone"]))
        if len(digits) not in (9, 11):
            raise MISError("bad_phone", "a Polish phone number has 9 digits")
        pid = m.create_patient(str(args["first_name"]).strip(), str(args["last_name"]).strip(), bd, str(args["phone"]))
        return {"registered": True, "patient_ref": s.ref(pid), "is_minor": m.is_minor(pid)}
    if name == "list_appointments":
        pid = _patient(s, args)
        return {"appointments": m.upcoming(pid)}
    if name == "search_slots":
        _need(args, "specialty")
        slots = m.search_slots(
            str(args["specialty"]), city=_opt(args, "city"), clinic_id=_opt(args, "clinic_id"),
            date_from=_opt(args, "date_from", DATE), date_to=_opt(args, "date_to", DATE),
            time_from=_opt(args, "time_from", TIME), time_to=_opt(args, "time_to", TIME),
            doctor_language=_opt(args, "doctor_language"))
        return {"slots": slots, "count": len(slots)}
    if name == "book":
        _need(args, "slot_id", "patient_ref")
        pid = _patient(s, args)
        return m.book(str(args["slot_id"]), pid, key=f"{args['slot_id']}:{pid}")
    if name == "reschedule":
        _need(args, "appointment_id", "new_slot_id")
        _own_appointment(s, str(args["appointment_id"]))
        return m.reschedule(str(args["appointment_id"]), str(args["new_slot_id"]))
    if name == "cancel":
        _need(args, "appointment_id")
        _own_appointment(s, str(args["appointment_id"]))
        return m.cancel(str(args["appointment_id"]), str(args.get("reason") or ""))
    if name == "add_to_waitlist":
        _need(args, "specialty")
        pid = _patient(s, args)
        if str(args["specialty"]) not in m.specialties:
            raise MISError("unknown_specialty", "unknown specialty")
        return m.add_waitlist(pid, str(args["specialty"]), _opt(args, "city"), _opt(args, "date_from", DATE),
                              _opt(args, "date_to", DATE), _opt(args, "time_from", TIME), _opt(args, "time_to", TIME))
    if name == "get_info":
        _need(args, "topic", "subject")
        return kb.lookup(str(args["topic"]), str(args["subject"]))
    if name == "handoff":
        reason = str(args.get("reason") or "other")
        s.handoff = {"reason": reason, "summary": str(args.get("summary") or "")}
        s.ended = True
        return {"transferred": True}
    if name == "emergency":
        s.emergency = {"category": str(args.get("category") or "model"), "by": "model"}
        s.ended = True
        return {"script_played": True, "reception_note": "urgent note created for reception"}
    if name == "end_call":
        s.ended = True
        return {"ended": True}
    raise MISError("unknown_tool", f"no tool named {name}")
