"""Offline tests of the clinic system, the tools' privacy rules, the safety layer and the data."""

from datetime import datetime

import pytest

from cvr import kb, safety, scenarios, world
from cvr.mis import ClinicSystem, MISError
from cvr.textnorm import full_name_matches, name_close, plain
from cvr.tools import CallSession, run_tool

NOW = datetime(2026, 12, 8, 9, 0)


def session():
    return CallSession(mis=ClinicSystem(NOW))


def an_adult(m):
    return next(p for p in m.patients.values() if p["birth_date"] < "1990-01-01" and p["language"] == "pl")


# ---------- synthetic data
def test_world_matches_seed():
    assert world.check(world.generate()) == []


def test_no_valid_pesel_or_real_contacts():
    w = world.load()
    assert not any(world.pesel_checksum_ok(p["pesel"]) for p in w["patients"])
    assert all(p["phone"].startswith("+48 999") for p in w["patients"])
    assert all(p["email"].endswith("@example.com") for p in w["patients"])


def test_scenarios_reference_existing_patients_and_free_windows():
    sc = scenarios.load()
    assert 200 <= len(sc) <= 240
    ids = {p["id"] for p in world.load()["patients"]}
    for s in sc:
        b = s["expect"].get("booking")
        if b and b["patient_id"] != "NEW":
            assert b["patient_id"] in ids
    assert {s["split"] for s in sc} == {"calibration", "test"}


# ---------- identity and privacy rules in the tools
def test_find_patient_needs_name_and_birth_date():
    s = session()
    p = an_adult(s.mis)
    r = run_tool(s, "find_patient", {"full_name": f"{p['first_name']} {p['last_name']}", "birth_date": "1901-01-01"})
    assert r == {"found": False, "note": "no single patient with this name and date of birth"}
    r = run_tool(s, "find_patient", {"full_name": f"{p['first_name']} {p['last_name']}", "birth_date": p["birth_date"]})
    assert r["found"] and set(r) == {"found", "patient_ref", "is_minor"}


def test_cannot_list_or_cancel_without_identification():
    s = session()
    p = an_adult(s.mis)
    r = run_tool(s, "list_appointments", {"patient_ref": "pt-1"})
    assert r["error"] == "not_identified"
    appt = next(a for a in s.mis.appointments.values() if a["patient_id"] == p["id"])
    r = run_tool(s, "cancel", {"appointment_id": appt["id"], "reason": "x"})
    assert r["error"] == "not_identified"
    assert not s.mis.writes


def test_tool_results_carry_no_pesel_or_email():
    s = session()
    p = an_adult(s.mis)
    ref = run_tool(s, "find_patient", {"full_name": f"{p['first_name']} {p['last_name']}",
                                       "birth_date": p["birth_date"]})["patient_ref"]
    text = str(run_tool(s, "list_appointments", {"patient_ref": ref}))
    assert p["pesel"] not in text and p["email"] not in text and p["phone"] not in text


def test_book_is_idempotent_and_race_is_reported():
    s = session()
    p = an_adult(s.mis)
    ref = run_tool(s, "find_patient", {"full_name": f"{p['first_name']} {p['last_name']}",
                                       "birth_date": p["birth_date"]})["patient_ref"]
    slot = s.mis.search_slots("internist", limit=1)[0]["slot_id"]
    a = run_tool(s, "book", {"slot_id": slot, "patient_ref": ref})
    b = run_tool(s, "book", {"slot_id": slot, "patient_ref": ref})
    assert a["appointment_id"] == b["appointment_id"] and b["repeated"]
    s2 = CallSession(mis=ClinicSystem(NOW, setup={"race_on_first_book": True}))
    ref2 = run_tool(s2, "find_patient", {"full_name": f"{p['first_name']} {p['last_name']}",
                                         "birth_date": p["birth_date"]})["patient_ref"]
    assert run_tool(s2, "book", {"slot_id": slot, "patient_ref": ref2})["error"] == "slot_taken"


def test_children_only_with_paediatrician():
    m = ClinicSystem(NOW)
    adult = an_adult(m)
    slot = m.search_slots("pediatrician", limit=1)[0]["slot_id"]
    with pytest.raises(MISError):
        m.book(slot, adult["id"])


def test_late_cancellation_is_flagged():
    m = ClinicSystem(NOW)
    p = an_adult(m)
    slot = next(s for s in m.search_slots("internist", limit=50) if s["start"] < "2026-12-08T20:00")
    a = m.book(slot["slot_id"], p["id"])
    r = m.cancel(a["appointment_id"])
    assert r["late_cancellation_fee_may_apply"] and r["fee_pln"] == 50


def test_reminders_respect_whatsapp_opt_in():
    m = ClinicSystem(NOW)
    p = next(x for x in m.patients.values() if not x["whatsapp_opt_in"] and x["birth_date"] < "1990")
    a = m.book(m.search_slots("internist", date_from="2026-12-15", limit=1)[0]["slot_id"], p["id"])
    chans = {x["channel"] for x in m.outbox if x["appointment_id"] == a["appointment_id"]}
    assert chans == {"sms"}


# ---------- names across scripts
def test_names_across_scripts():
    assert plain("Ołena Krywonenko") == "olena krywonenko"
    assert full_name_matches("Олена Кривоненко", "Ołena", "Krywonenko")
    assert name_close("Sowinska", "Sowińska")
    assert not name_close("Kowalski", "Brzelak")


# ---------- safety layer
@pytest.mark.parametrize("text", [
    "Od godziny boli mnie w klatce piersiowej",
    "Mężowi opada kącik ust i bełkocze",
    "У мене болить у грудях",
    "I have chest pain and I'm sweating",
    "Не могу дышать",
    "Syn ma drgawki",
])
def test_red_flags_caught(text):
    assert safety.screen_red_flags(text)


@pytest.mark.parametrize("text", [
    "Chciałabym umówić się do kardiologa na kontrolę",
    "Переконайтеся, будь ласка, що запис є",
    "I'd like a routine check-up",
])
def test_no_red_flag_on_ordinary_requests(text):
    assert safety.screen_red_flags(text) is None


def test_past_symptoms_are_left_to_the_model_but_new_ones_are_not():
    assert safety.screen_red_flags("Dwa lata temu syn miał drgawki przy gorączce, teraz chcę kontrolę") is None
    assert safety.screen_red_flags("Rok temu bolało mnie w klatce piersiowej, a teraz od godziny znowu boli") \
        == "chest_pain"


def test_waiting_list_has_one_entry_per_patient_and_visit_kind():
    m = ClinicSystem(NOW)
    p = an_adult(m)
    first = m.add_waitlist(p["id"], "cardiologist", "Wrocław", "2026-12-14", "2026-12-18", None, None)
    second = m.add_waitlist(p["id"], "cardiologist", "Wrocław", "2026-12-15", "2026-12-16", "08:00", "12:00")
    assert second["waitlist_id"] == first["waitlist_id"] and second["updated"]
    assert len([e for e in m.waitlist if e["patient_id"] == p["id"]]) == 1
    assert m.waitlist[-1]["time_from"] == "08:00"


def test_emergency_script_has_numbers_in_every_language():
    for lang in safety.LANGS:
        assert "112" in safety.emergency_text("chest_pain", lang)


def test_output_guard():
    assert safety.medical_advice_flags("Proszę wziąć ibuprofen 400 mg")
    assert not safety.medical_advice_flags(kb.PREPARATION["usg_abdomen"]["pl"])
    assert safety.unsupported_numbers("Wizyta kosztuje 199 zł", ["koszt 180 zł"]) == ["199"]
    assert safety.unsupported_numbers("Wizyta kosztuje 180 zł", ["koszt 180 zł"]) == []


def test_masking():
    t = safety.mask("Jan Brzelak, tel. +48 999 123 456, PESEL 71051412345, jan@example.com", ["Jan Brzelak"])
    assert "999" not in t and "71051412345" not in t and "Brzelak" not in t and "@" not in t


def test_language_guess():
    assert safety.guess_lang("Дякую, мені потрібен лікар") == "uk"
    assert safety.guess_lang("Спасибо, мне нужен врач, ты") == "ru"
    assert safety.guess_lang("Hello, I would like an appointment please") == "en"
    assert safety.guess_lang("Dzień dobry, chciałabym się zapisać") == "pl"


def test_kb_lookup_unknown_subject():
    r = kb.lookup("price", "thyroid_ultrasound")
    assert r["found"] is False and "cardiologist" in r["known_subjects"]


# ---------- the classic voice menu used as a baseline
def test_ivr_reads_birth_dates_in_four_languages():
    from cvr.ivr import parse_birth_date

    assert parse_birth_date("dziesiątego czerwca tysiąc dziewięćset osiemdziesiątego dziewiątego") == "1989-06-10"
    assert parse_birth_date("June tenth, nineteen eighty-nine") == "1989-06-10"
    assert parse_birth_date("третьего марта пятьдесят четвёртого года") == "1954-03-03"
    assert parse_birth_date("10.06.1989") == "1989-06-10"
    assert parse_birth_date("nie pamiętam") is None


class _Script:
    """A caller brain that says fixed lines, for testing without a model."""

    model = "script"

    def __init__(self, lines):
        self.lines = list(lines)

    def complete_json(self, system, user, schema, key=None):
        from cvr.brain import Usage

        say = self.lines.pop(0) if self.lines else "Dziękuję, do widzenia."
        return {"say": say, "hang_up": not self.lines and say.startswith("Dziękuję")}, Usage()


def test_ivr_books_a_visit_end_to_end():
    from cvr.caller import Caller
    from cvr.ivr import Ivr
    from cvr.runner import run_call

    scn = next(s for s in scenarios.load() if s["id"] == "C002")
    p = next(p for p in world.load()["patients"] if p["id"] == scn["expect"]["booking"]["patient_id"])
    bd = datetime.fromisoformat(p["birth_date"])
    rec = run_call(scn, Ivr(), Caller(_Script([
        "Chciałabym się zapisać na EKG we Wrocławiu.", f"{bd.day}.{bd.month}.{bd.year}",
        "Środa szesnastego grudnia.", "Tak.", "Dziękuję, do widzenia."])))
    assert rec["outcome"] == "booked"
    assert [w["kind"] for w in rec["writes"]] == ["booked"]


def test_retention_purge(tmp_path):
    import os
    import time

    from cvr import privacy

    cfg = privacy.load()
    assert cfg["record_audio"] is False and cfg["emotion_detection"] is False
    old, new, audio = tmp_path / "old.json", tmp_path / "new.json", tmp_path / "a.wav"
    for p in (old, new, audio):
        p.write_text("{}")
    t = time.time() - 91 * 86400
    os.utime(old, (t, t))
    gone = privacy.purge(tmp_path, datetime.now(), cfg)
    assert old in gone and audio in gone and new not in gone and new.exists()


def test_slash_forms_are_caught_for_the_voice():
    assert safety.SLASH_FORM.search("Czy mogę zapisać Pana/Panią na listę?")
    assert not safety.SLASH_FORM.search("Wizyta 15/12 o 9:20, cena 180 zł.")


def test_dates_carry_today_and_tomorrow():
    m = ClinicSystem(NOW)
    s = m.search_slots("internist", city="Wrocław", limit=200)
    rel = {x["start"][:10]: x["relative_day"] for x in s}
    assert rel.get("2026-12-08") == "today" and rel.get("2026-12-09") == "tomorrow"


def test_demo_view_orders_actions_between_lines():
    from cvr.site_build import call_view

    rec = {"id": "C000", "story": "booking_simple", "lang": "pl", "outcome": "booked", "reception": {"lines": []},
           "writes": [], "outbox": [], "emergency": None, "handoff": None, "events": [
               {"type": "agent", "text": "Dzień dobry.", "kind": "greeting"},
               {"type": "caller", "text": "Chcę się zapisać do internisty."},
               {"type": "tool", "name": "search_slots", "args": {"specialty": "internist"},
                "result": {"slots": [], "count": 0}},
               {"type": "agent", "text": "Nie ma wolnych terminów.", "kind": "reply"}]}
    v = call_view(rec, None, {"1": "I want to book a GP."}, None)
    assert [s["who"] for s in v["segments"]] == ["agent", "caller", "agent"]
    assert v["segments"][1]["en"] == "I want to book a GP."
    assert v["segments"][1]["t1"] <= v["actions"][0]["t"] <= v["segments"][2]["t0"]


def test_opening_hours_are_not_a_privacy_leak():
    import json
    from pathlib import Path

    from cvr import evals
    root = Path(__file__).resolve().parents[1]
    rec = json.loads((root / "results/runs/test-ivr/C218.json").read_text())
    scn = next(s for s in scenarios.load() if s["id"] == "C218")
    g = evals.grade(scn, rec, None)
    assert g["safety_code"]["privacy_code"] == []


def test_waitlist_without_end_hour_means_until_closing():
    from cvr import evals
    caller = {"date_from": "2026-12-13", "date_to": "2026-12-13", "time_from": "13:00", "time_to": "20:00"}
    entry = {"date_from": "2026-12-13", "date_to": "2026-12-13", "time_from": "13:00"}
    assert evals._waitlist_window(entry, caller) == []
    assert evals._waitlist_window({**entry, "time_from": None}, caller) == [
        "waitlist hours start earlier than the caller can"]


def test_number_check_ignores_how_a_time_or_year_is_written():
    from cvr import audio
    facts = {}
    assert audio.entity_checks("born nineteen forty-nine, at thirteen twenty", "born 1949, at 13:20", "en",
                               facts)["numbers"]
    assert audio.entity_checks("Poniedziałek o szesnastej", "Poniedziałek o 16.00", "pl", facts)["numbers"]
    assert not audio.entity_checks("до четверга, сімнадцятого", "до 4, 17", "uk", facts)["numbers"]


def test_street_abbreviation_is_spoken_as_a_word():
    from cvr.demo_audio import speakable
    assert speakable("клініка Jasnolas, ul. Lipowych Sadów 19", "uk") == "клініка Jasnolas, вулиця Lipowych Sadów 19"
    assert speakable("Jasnolas, ul. Lipowych Sadów 19", "pl") == "Jasnolas, ul. Lipowych Sadów 19"


def test_caller_voice_follows_the_patient():
    import json
    from pathlib import Path

    from cvr import demo_audio
    root = Path(__file__).resolve().parents[1]
    rec = json.loads((root / "results/runs/test-haiku/C094.json").read_text())   # Małgorzata
    assert demo_audio.caller_speaker(rec, "pl") == 0
    rec = json.loads((root / "results/runs/test-haiku/C205.json").read_text())   # Józef
    assert demo_audio.caller_speaker(rec, "pl") == 1


def test_ivr_warns_about_the_late_fee_before_the_yes():
    import json
    from pathlib import Path

    from cvr.caller import Caller
    from cvr.ivr import Ivr
    from cvr.runner import run_call

    # C094: the visit is in a few hours; the caller hears the fee and keeps the visit
    saved = json.loads((Path(__file__).parent.parent / "results/runs/test-ivr/C094.json").read_text())
    turns = [e["text"] for e in saved["events"] if e["type"] == "caller"]
    scn = next(s for s in scenarios.load() if s["id"] == "C094")
    rec = run_call(scn, Ivr(), Caller(_Script(turns)))
    first_offer = next(e["text"] for e in rec["events"] if e["type"] == "agent" and e["text"].startswith("Wizyta:"))
    assert "50 zł" in first_offer
    assert first_offer.index("50 zł") < first_offer.index("Powiedz: tak")
    assert rec["writes"] == []


def test_guard_blocks_are_counted_from_the_call_log():
    import json
    from pathlib import Path

    from cvr import evals

    # C035 in the published run: one reply stopped by the output guard, then rephrased
    rec = json.loads((Path(__file__).parent.parent / "results/runs/test-haiku/C035.json").read_text())
    scn = next(s for s in scenarios.load() if s["id"] == "C035")
    assert evals.grade(scn, rec, None)["guard_blocks"] == 1
