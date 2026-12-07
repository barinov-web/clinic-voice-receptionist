"""A mock clinic management system (in Polish: system gabinetowy / MIS).

Plays the part of a real clinic calendar so the agent's work can be checked by the state of the
system after the call, not by what the agent said. Field names are our own; appointment statuses
follow the common pattern of Polish booking systems (booked / cancelled / technical hold).
Every write is logged with the call time, so a test can see exactly what changed.

A real deployment replaces this class with an adapter to the clinic's system; the tools the agent
uses stay the same.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta

from . import world as world_mod
from .textnorm import full_name_matches

_WORLD_CACHE: dict | None = None


def base_world() -> dict:
    global _WORLD_CACHE
    if _WORLD_CACHE is None:
        _WORLD_CACHE = world_mod.load()
    return _WORLD_CACHE


class MISError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ClinicSystem:
    def __init__(self, now: datetime, world: dict | None = None, setup: dict | None = None, readonly: bool = False):
        w = (world or base_world()) if readonly else copy.deepcopy(world or base_world())
        self.now = now
        self.clinics = {c["id"]: c for c in w["clinics"]}
        self.specialties = {s["code"]: s for s in w["specialties"]}
        self.doctors = {d["id"]: d for d in w["doctors"]}
        self.slots = {s["id"]: s for s in w["slots"]}
        self.patients = {p["id"]: p for p in w["patients"]}
        self.appointments = {a["id"]: a for a in w["appointments"]}
        self.waitlist: list[dict] = []
        self.outbox: list[dict] = []      # SMS / WhatsApp messages queued for sending
        self.writes: list[dict] = []      # every change, in order
        self._idem: dict[str, str] = {}
        self._new_patient_n = 0
        self._new_appt_n = 0
        self.setup = setup or {}
        self._race_armed = bool(self.setup.get("race_on_first_book"))
        for a in self.setup.get("extra_appointments", []):
            self.appointments[a["id"]] = {**a}
            self.slots[a["slot_id"]]["status"] = "booked"

    # ---------- helpers
    def _log(self, kind: str, **data):
        self.writes.append({"seq": len(self.writes) + 1, "kind": kind, **data})

    def doctor_name(self, did: str) -> str:
        d = self.doctors[did]
        return " ".join(x for x in (d["title"], d["first_name"], d["last_name"]) if x)

    def slot_view(self, sid: str) -> dict:
        s = self.slots[sid]
        d = self.doctors[s["doctor_id"]]
        c = self.clinics[s["clinic_id"]]
        days = (datetime.fromisoformat(s["start"]).date() - self.now.date()).days
        relative = {0: "today", 1: "tomorrow"}.get(days, f"in {days} days" if days > 1 else "past")
        return {"slot_id": sid, "start": s["start"], "weekday": _weekday(s["start"]), "relative_day": relative,
                "specialty": s["specialty"], "doctor": self.doctor_name(d["id"]),
                "doctor_languages": d["languages"], "clinic_id": c["id"], "clinic": c["name"],
                "address": c["address"]}

    def is_minor(self, pid: str) -> bool:
        b = datetime.fromisoformat(self.patients[pid]["birth_date"])
        age = self.now.year - b.year - ((self.now.month, self.now.day) < (b.month, b.day))
        return age < 18

    # ---------- reads
    def find_patient(self, full_name: str, birth_date: str) -> str | None:
        hits = [p["id"] for p in self.patients.values()
                if p["birth_date"] == birth_date and full_name_matches(full_name, p["first_name"], p["last_name"])]
        return hits[0] if len(hits) == 1 else None

    def upcoming(self, pid: str) -> list[dict]:
        out = []
        for a in self.appointments.values():
            if a["patient_id"] == pid and a["status"] == "booked":
                s = self.slots[a["slot_id"]]
                if datetime.fromisoformat(s["start"]) >= self.now:
                    out.append({"appointment_id": a["id"], **{k: v for k, v in self.slot_view(s["id"]).items()
                                                               if k != "slot_id"}})
        return sorted(out, key=lambda x: (x["start"], x["appointment_id"]))

    def search_slots(self, specialty: str, city: str | None = None, clinic_id: str | None = None,
                     date_from: str | None = None, date_to: str | None = None, time_from: str | None = None,
                     time_to: str | None = None, doctor_language: str | None = None, limit: int = 3) -> list[dict]:
        if specialty not in self.specialties:
            raise MISError("unknown_specialty", f"unknown specialty {specialty!r}")
        earliest = self.now + timedelta(hours=1)
        d_from = date_from or self.now.date().isoformat()
        d_to = date_to or world_mod.LAST_DAY.isoformat()
        res = []
        for s in self.slots.values():
            if s["status"] != "free" or s["specialty"] != specialty:
                continue
            c = self.clinics[s["clinic_id"]]
            if clinic_id and s["clinic_id"] != clinic_id:
                continue
            if city and _fold_city(c["city"]) != _fold_city(city):
                continue
            st = datetime.fromisoformat(s["start"])
            if st < earliest or not (d_from <= s["start"][:10] <= d_to):
                continue
            hhmm = s["start"][11:16]
            if time_from and hhmm < time_from:
                continue
            if time_to and hhmm >= time_to:
                continue
            if doctor_language and doctor_language not in self.doctors[s["doctor_id"]]["languages"]:
                continue
            res.append(s)
        res.sort(key=lambda s: (s["start"], s["id"]))
        return [self.slot_view(s["id"]) for s in res[:limit]]

    # ---------- writes
    def create_patient(self, first_name: str, last_name: str, birth_date: str, phone: str) -> str:
        self._new_patient_n += 1
        pid = f"PN{self._new_patient_n:03d}"
        self.patients[pid] = {"id": pid, "first_name": first_name, "last_name": last_name, "gender": "",
                              "birth_date": birth_date, "phone": phone, "email": "", "pesel": "",
                              "language": "", "sms_reminders": True, "whatsapp_opt_in": False,
                              "note": "registered by phone; ID and PESEL to be checked at the first visit"}
        self._log("patient_created", patient_id=pid, birth_date=birth_date)
        return pid

    def book(self, slot_id: str, pid: str, key: str | None = None) -> dict:
        if key and key in self._idem:
            return {"appointment_id": self._idem[key], "repeated": True}
        if slot_id not in self.slots:
            raise MISError("unknown_slot", "no such slot")
        s = self.slots[slot_id]
        if self._race_armed:
            # another caller (or the online calendar) takes this slot a moment before us
            self._race_armed = False
            s["status"] = "booked"
            self._log("slot_taken_elsewhere", slot_id=slot_id)
        if s["status"] != "free":
            raise MISError("slot_taken", "this slot was just taken; search again")
        if datetime.fromisoformat(s["start"]) < self.now + timedelta(hours=1):
            raise MISError("too_late", "slot starts too soon")
        minor = self.is_minor(pid)
        if s["specialty"] == "pediatrician" and not minor:
            raise MISError("wrong_age", "paediatric slots are for patients under 18")
        self._new_appt_n += 1
        aid = f"AV{self._new_appt_n:03d}"
        self.appointments[aid] = {"id": aid, "patient_id": pid, "slot_id": slot_id, "status": "booked",
                                  "source": "voice_agent", "created_at": self.now.isoformat(timespec="minutes")}
        s["status"] = "booked"
        if key:
            self._idem[key] = aid
        self._log("booked", appointment_id=aid, patient_id=pid, slot_id=slot_id)
        self._queue_reminders(aid)
        return {"appointment_id": aid, **self.slot_view(slot_id)}

    def cancel(self, aid: str, reason: str = "") -> dict:
        a = self.appointments.get(aid)
        if not a or a["status"] != "booked":
            raise MISError("unknown_appointment", "no such booked appointment")
        s = self.slots[a["slot_id"]]
        late = datetime.fromisoformat(s["start"]) - self.now < timedelta(hours=24)
        a["status"] = "cancelled"
        a["cancel_reason"] = reason
        a["late_cancellation"] = late
        s["status"] = "free"
        self._log("cancelled", appointment_id=aid, patient_id=a["patient_id"], slot_id=s["id"], late=late)
        self.outbox = [m for m in self.outbox if m.get("appointment_id") != aid or m["kind"] != "reminder"]
        self._message(a["patient_id"], aid, "cancellation", s["start"])
        return {"appointment_id": aid, "status": "cancelled", "late_cancellation_fee_may_apply": late,
                "fee_pln": 50 if late else 0}

    def reschedule(self, aid: str, new_slot_id: str) -> dict:
        a = self.appointments.get(aid)
        if not a or a["status"] != "booked":
            raise MISError("unknown_appointment", "no such booked appointment")
        old = self.slots[a["slot_id"]]
        new = self.slots.get(new_slot_id)
        if not new:
            raise MISError("unknown_slot", "no such slot")
        if new["specialty"] != old["specialty"]:
            raise MISError("wrong_specialty", "a visit can only be moved to a slot of the same kind")
        late = datetime.fromisoformat(old["start"]) - self.now < timedelta(hours=24)
        res = self.book(new_slot_id, a["patient_id"])
        a["status"] = "cancelled"
        a["cancel_reason"] = f"moved to {res['appointment_id']}"
        a["late_cancellation"] = late
        old["status"] = "free"
        self.outbox = [m for m in self.outbox if m.get("appointment_id") != aid]
        self._log("rescheduled", old_appointment_id=aid, new_appointment_id=res["appointment_id"],
                  patient_id=a["patient_id"], from_slot=old["id"], to_slot=new_slot_id, late=late)
        return {**res, "moved_from": aid, "late_change_fee_may_apply": late, "fee_pln": 50 if late else 0}

    def add_waitlist(self, pid: str, specialty: str, city: str | None, date_from: str | None, date_to: str | None,
                     time_from: str | None, time_to: str | None) -> dict:
        old = next((e for e in self.waitlist if e["patient_id"] == pid and e["specialty"] == specialty), None)
        if old:  # one entry per patient and kind of visit: a second call updates it
            old.update({"city": city, "date_from": date_from, "date_to": date_to, "time_from": time_from,
                        "time_to": time_to})
            self._log("waitlist_updated", waitlist_id=old["id"], patient_id=pid, specialty=specialty)
            return {"waitlist_id": old["id"], "updated": True, "how_notified": "SMS when a matching slot frees up"}
        entry = {"id": f"W{len(self.waitlist) + 1:03d}", "patient_id": pid, "specialty": specialty, "city": city,
                 "date_from": date_from, "date_to": date_to, "time_from": time_from, "time_to": time_to,
                 "created_at": self.now.isoformat(timespec="minutes"), "notify": "sms"}
        self.waitlist.append(entry)
        self._log("waitlisted", waitlist_id=entry["id"], patient_id=pid, specialty=specialty)
        return {"waitlist_id": entry["id"], "how_notified": "SMS when a matching slot frees up"}

    # ---------- reminders (SMS by default, WhatsApp only with opt-in)
    def _queue_reminders(self, aid: str):
        a = self.appointments[aid]
        start = datetime.fromisoformat(self.slots[a["slot_id"]]["start"])
        self._message(a["patient_id"], aid, "confirmation", start.isoformat(timespec="minutes"))
        for hours in (48, 3):
            at = start - timedelta(hours=hours)
            if at > self.now:
                self._message(a["patient_id"], aid, "reminder", start.isoformat(timespec="minutes"),
                              send_at=at.isoformat(timespec="minutes"))

    def _message(self, pid: str, aid: str, kind: str, start: str, send_at: str | None = None):
        p = self.patients[pid]
        channels = []
        if p.get("sms_reminders", True):
            channels.append("sms")
        if p.get("whatsapp_opt_in"):
            channels.append("whatsapp")
        for ch in channels:
            self.outbox.append({"patient_id": pid, "appointment_id": aid, "kind": kind, "channel": ch,
                                "visit_start": start, "send_at": send_at or self.now.isoformat(timespec="minutes")})


def _weekday(iso: str) -> str:
    return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][
        datetime.fromisoformat(iso).weekday()]


def _fold_city(c: str) -> str:
    from .textnorm import plain

    c = plain(c)
    return {"wroclaw": "wroclaw", "breslau": "wroclaw", "vroclav": "wroclaw", "vrotslav": "wroclaw",
            "wroclav": "wroclaw", "krakow": "krakow", "cracow": "krakow", "krakiv": "krakow",
            "krakiw": "krakow", "krakov": "krakow"}.get(c, c)
