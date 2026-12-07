"""Synthetic clinic network: clinics, doctors, a 3-week schedule, patients and their visits.

Everything here is invented and generated from a seed:
- the network "Jasnolas" (no clinic or company of this name was found in the Polish court
  register KRS or on the web, checked 7 Dec 2026), its street names and phone numbers;
- doctor and patient surnames are built from random syllables and Polish-style endings;
- phone numbers start with +48 999 (not assigned to any operator), e-mails use example.com,
  PESEL numbers have a wrong check digit on purpose.

`cvr generate` writes data/world/*.json; `cvr generate --check` proves the committed files are
exactly what the seed produces.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import WORLD_DIR

SEED = 20261207
FIRST_DAY = date(2026, 12, 7)   # Monday; calls in the scenarios happen in this week
LAST_DAY = date(2026, 12, 23)   # the schedule ends before Christmas Eve (a public holiday in Poland)
NETWORK = "Jasnolas"
NETWORK_PHONE = "+48 999 100 200"

CLINICS = [
    # id, city, district, street (invented), hours Mon-Fri, Saturday hours or None, extras
    ("WRO-SM", "Wrocław", "Stare Miasto", "ul. Zielonych Klonów 14", ("07:30", "20:00"), ("08:00", "14:00"),
     ["lab", "usg", "ekg"]),
    ("WRO-KR", "Wrocław", "Krzyki", "ul. Jasnolaska 3", ("07:30", "20:00"), ("08:00", "14:00"),
     ["lab", "usg", "ekg", "mri"]),
    ("WRO-PP", "Wrocław", "Psie Pole", "ul. Sosnowej Polany 8", ("08:00", "19:00"), None, ["lab", "ekg"]),
    ("WRO-FA", "Wrocław", "Fabryczna", "ul. Modrzewiowych Ogrodów 21", ("08:00", "19:00"), None,
     ["lab", "usg"]),
    ("WRO-JA", "Wrocław", "Jagodno", "ul. Brzozowych Alej 5", ("08:00", "18:00"), None, ["lab"]),
    ("WRO-SR", "Wrocław", "Śródmieście", "ul. Kasztanowego Dworu 11", ("07:30", "20:00"), ("08:00", "13:00"),
     ["lab", "usg", "ekg"]),
    ("KRK-SM", "Kraków", "Stare Miasto", "ul. Wrzosowego Wzgórza 7", ("07:30", "20:00"), ("08:00", "14:00"),
     ["lab", "usg", "ekg", "mri"]),
    ("KRK-PG", "Kraków", "Podgórze", "ul. Lipowych Sadów 19", ("08:00", "19:00"), None, ["lab", "usg"]),
    ("KRK-NH", "Kraków", "Nowa Huta", "ul. Jaworowego Stoku 2", ("08:00", "19:00"), None, ["lab", "ekg"]),
    ("KRK-BR", "Kraków", "Bronowice", "ul. Akacjowego Brzegu 16", ("08:00", "18:00"), None, ["lab"]),
]

# code, Polish name, English name, minutes per visit, price PLN, share of slots already booked
SPECIALTIES = [
    ("internist", "internista", "GP / internal medicine", 15, 180, 0.80),
    ("pediatrician", "pediatra", "paediatrician", 15, 190, 0.80),
    ("gynecologist", "ginekolog", "gynaecologist", 20, 250, 0.85),
    ("cardiologist", "kardiolog", "cardiologist", 20, 280, 0.88),
    ("dermatologist", "dermatolog", "dermatologist", 20, 250, 0.90),
    ("orthopedist", "ortopeda", "orthopaedist", 20, 270, 0.85),
    ("ophthalmologist", "okulista", "ophthalmologist", 20, 240, 0.85),
    ("ent", "laryngolog", "ENT doctor", 20, 240, 0.80),
    ("endocrinologist", "endokrynolog", "endocrinologist", 20, 270, 0.90),
    ("neurologist", "neurolog", "neurologist", 20, 280, 0.90),
    ("usg_abdomen", "USG jamy brzusznej", "abdominal ultrasound", 20, 220, 0.75),
    ("ekg", "EKG", "ECG", 10, 80, 0.50),
    ("mri", "rezonans magnetyczny", "MRI scan", 40, 750, 0.80),
]
SPEC = {s[0]: s for s in SPECIALTIES}

# how many doctors per specialty in the network
DOCTORS_PER_SPEC = {"internist": 12, "pediatrician": 7, "gynecologist": 5, "cardiologist": 4, "dermatologist": 4,
                    "orthopedist": 4, "ophthalmologist": 3, "ent": 3, "endocrinologist": 2, "neurologist": 2,
                    "usg_abdomen": 4, "ekg": 4, "mri": 2}
NEEDS_EXTRA = {"usg_abdomen": "usg", "ekg": "ekg", "mri": "mri"}

# Invented surname parts. Combined they give Polish-sounding names that are not common real surnames.
ROOTS = ["Brzel", "Gromin", "Leszmar", "Wardzi", "Kramin", "Zdrob", "Molen", "Kwielin", "Trzemil", "Sowin",
         "Dobrzel", "Jaskrow", "Klimon", "Wiecmar", "Ostryn", "Bielom", "Sadlew", "Gaweł", "Hulan", "Jedlin",
         "Pramil", "Gostyl", "Marchel", "Nawoj", "Pastur", "Chrobil", "Zdunel", "Tyszel", "Ulan", "Wichr", "Jodlin",
         "Brzemin", "Cierlew", "Drabin", "Fijał", "Wiklin", "Hajd", "Jarom", "Kubal", "Łozin", "Czerlin", "Nowiel",
         "Dzierwin", "Pękal", "Rybin", "Ostrzel", "Turbil", "Wilmar", "Zielon", "Bartoł"]
ENDINGS_M = ["ski", "ak", "czyk", "ewicz", "ik", "owski", "ec", "iński"]
ENDINGS_F = ["ska", "ak", "czyk", "ewicz", "ik", "owska", "iec", "ińska"]
FIRST_M = ["Adam", "Bartosz", "Damian", "Filip", "Grzegorz", "Jakub", "Kamil", "Łukasz", "Marek", "Michał",
           "Paweł", "Piotr", "Rafał", "Szymon", "Tomasz", "Wojciech", "Zbigniew", "Andrzej", "Henryk", "Józef"]
FIRST_F = ["Agnieszka", "Anna", "Barbara", "Ewa", "Halina", "Joanna", "Katarzyna", "Magdalena", "Małgorzata",
           "Maria", "Marta", "Monika", "Natalia", "Olga", "Renata", "Teresa", "Zofia", "Krystyna", "Elżbieta",
           "Helena"]
# Ukrainian patients: first names and surname endings in the Polish transliteration used in clinic records
UA_FIRST_M = ["Ołeksandr", "Andrij", "Dmytro", "Serhij", "Wasyl", "Taras", "Mykoła", "Bohdan"]
UA_FIRST_F = ["Ołena", "Natalia", "Iryna", "Oksana", "Tetiana", "Switłana", "Hałyna", "Julia"]
UA_ROOTS = ["Krywon", "Zawir", "Perewal", "Bilyn", "Stepl", "Hrybal", "Wyrob", "Łuhow", "Myrosz", "Dowhal"]
UA_ENDINGS = ["enko", "uk", "ynec", "ak", "ewycz"]
EN_FIRST_M = ["James", "Daniel", "Oliver", "Thomas"]
EN_FIRST_F = ["Emma", "Sarah", "Laura", "Olivia"]
EN_LAST = ["Pembrose", "Wexley", "Thornwick", "Ellisford", "Harbridge", "Ashcombe"]


@dataclass(frozen=True)
class Slot:
    id: str
    doctor_id: str
    clinic_id: str
    specialty: str
    start: str  # ISO local time, Europe/Warsaw
    end: str


def _surname(rng: random.Random, gender: str) -> str:
    root = rng.choice(ROOTS)
    if root.endswith(("sz", "cz", "rz", "ł", "j")):
        # these roots only take endings that sound natural after them
        ends = ["ak", "ewicz", "owska", "yk"] if gender == "f" else ["ak", "ewicz", "owski", "yk"]
    else:
        ends = ENDINGS_F if gender == "f" else ENDINGS_M
    end = rng.choice(ends)
    if root.endswith("n") and end in ("ska", "ski"):
        root = root[:-1] + "ń"  # Sowin + ska -> Sowińska
    if root[-1] == end[0]:  # avoid double letters at the join
        end = end[1:]
    return root + end


def fake_pesel(rng: random.Random, birth: date, gender: str) -> str:
    """A PESEL-shaped number whose check digit is deliberately wrong."""
    yy, mm, dd = birth.year % 100, birth.month, birth.day
    if birth.year >= 2000:
        mm += 20
    serial = rng.randint(0, 999)
    sex = rng.choice([1, 3, 5, 7, 9]) if gender == "m" else rng.choice([0, 2, 4, 6, 8])
    body = f"{yy:02d}{mm:02d}{dd:02d}{serial:03d}{sex}"
    weights = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    check = (10 - sum(int(c) * w for c, w in zip(body, weights, strict=True)) % 10) % 10
    return body + str((check + 1 + rng.randint(0, 8)) % 10)


def pesel_checksum_ok(p: str) -> bool:
    if len(p) != 11 or not p.isdigit():
        return False
    weights = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    check = (10 - sum(int(c) * w for c, w in zip(p[:10], weights, strict=True)) % 10) % 10
    return check == int(p[10])


def fake_phone(rng: random.Random) -> str:
    return f"+48 999 {rng.randint(0, 999):03d} {rng.randint(0, 999):03d}"


def _days():
    d = FIRST_DAY
    while d <= LAST_DAY:
        yield d
        d += timedelta(days=1)


def _t(d: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(d.year, d.month, d.day, h, m)


def generate(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    clinics = []
    for cid, city, district, street, wk, sat, extras in CLINICS:
        clinics.append({
            "id": cid, "city": city, "district": district, "name": f"{NETWORK} {city} {district}",
            "address": f"{street}, {city}", "hours_weekdays": list(wk), "hours_saturday": list(sat) if sat else None,
            "services": extras, "parking": rng.choice(["free car park for patients", "paid street parking",
                                                       "small car park behind the building"]),
        })

    # doctors and their weekly pattern
    doctors = []
    used_names = set()
    n = 0
    for code, *_ in SPECIALTIES:
        for _ in range(DOCTORS_PER_SPEC[code]):
            n += 1
            gender = rng.choice(["f", "m"])
            while True:
                first = rng.choice(FIRST_F if gender == "f" else FIRST_M)
                last = _surname(rng, gender)
                if (first, last) not in used_names:
                    used_names.add((first, last))
                    break
            need = NEEDS_EXTRA.get(code)
            options = [c for c in clinics if need is None or need in c["services"]]
            if code == "pediatrician":
                options = [c for c in options if c["id"] not in ("WRO-JA", "KRK-BR")] or options
            home = rng.choice(options)
            second = rng.choice(options)
            weekdays = sorted(rng.sample(range(5), rng.choice([2, 3, 3, 4])))
            pattern = []
            for wd in weekdays:
                clinic = home if rng.random() < 0.7 else second
                morning = rng.random() < 0.5
                start, end = ("08:00", "14:00") if morning else ("13:00", "19:00")
                if code in ("ekg", "usg_abdomen", "mri"):
                    start, end = ("08:00", "18:00")
                pattern.append({"weekday": wd, "clinic_id": clinic["id"], "start": start, "end": end})
            if home["hours_saturday"] and code in ("internist", "pediatrician", "gynecologist") and rng.random() < 0.3:
                pattern.append({"weekday": 5, "clinic_id": home["id"], "start": "08:00", "end": "13:00"})
            langs = ["pl"]
            if rng.random() < 0.35:
                langs.append("en")
            if rng.random() < 0.15:
                langs.append("uk")
            title = "lek." if rng.random() < 0.6 else "dr n. med."
            if code in ("ekg", "usg_abdomen", "mri"):
                title = "lek." if code != "ekg" else ""
            doctors.append({"id": f"D{n:03d}", "title": title, "first_name": first, "last_name": last,
                            "gender": gender, "specialty": code, "languages": langs, "pattern": pattern})

    # slots
    slots = []
    for doc in doctors:
        minutes = SPEC[doc["specialty"]][3]
        for d in _days():
            for p in doc["pattern"]:
                if p["weekday"] != d.weekday():
                    continue
                t, end = _t(d, p["start"]), _t(d, p["end"])
                while t + timedelta(minutes=minutes) <= end:
                    sid = f"S{len(slots) + 1:05d}"
                    slots.append(Slot(sid, doc["id"], p["clinic_id"], doc["specialty"], t.isoformat(timespec="minutes"),
                                      (t + timedelta(minutes=minutes)).isoformat(timespec="minutes")))
                    t += timedelta(minutes=minutes)

    # patients
    patients = []
    for i in range(1, 1201):
        r = rng.random()
        kind = "pl" if r < 0.74 else ("ua" if r < 0.92 else "en")
        gender = rng.choice(["f", "m"])
        if kind == "pl":
            first = rng.choice(FIRST_F if gender == "f" else FIRST_M)
            last = _surname(rng, gender)
            lang = "pl"
        elif kind == "ua":
            first = rng.choice(UA_FIRST_F if gender == "f" else UA_FIRST_M)
            last = rng.choice(UA_ROOTS) + rng.choice(UA_ENDINGS)
            lang = rng.choice(["uk", "uk", "pl", "ru"])
        else:
            first = rng.choice(EN_FIRST_F if gender == "f" else EN_FIRST_M)
            last = rng.choice(EN_LAST)
            lang = "en"
        child = rng.random() < 0.16
        if child:
            birth = date(rng.randint(2012, 2025), rng.randint(1, 12), rng.randint(1, 28))
        else:
            birth = date(rng.randint(1938, 2006), rng.randint(1, 12), rng.randint(1, 28))
        patients.append({
            "id": f"P{i:04d}", "first_name": first, "last_name": last, "gender": gender,
            "birth_date": birth.isoformat(), "phone": fake_phone(rng),
            "email": f"patient{i:04d}@example.com", "pesel": fake_pesel(rng, birth, gender),
            "language": lang, "sms_reminders": rng.random() < 0.93, "whatsapp_opt_in": rng.random() < 0.35,
        })
    # children share a phone with a parent-like adult record; good enough for the scenarios
    adults = [p for p in patients if p["birth_date"] < "2008-01-01"]
    for p in patients:
        if p["birth_date"] >= "2008-01-01":
            p["phone"] = rng.choice(adults)["phone"]
            p["guardian_note"] = "minor: a parent or legal guardian calls"

    # bookings: fill a share of slots, sooner days fuller
    appointments = []
    peds = [p for p in patients if p["birth_date"] >= "2008-01-01"]
    grown = [p for p in patients if p["birth_date"] < "2008-01-01"]
    status = {}
    for s in slots:
        base = SPEC[s.specialty][5]
        day_index = (date.fromisoformat(s.start[:10]) - FIRST_DAY).days
        fill = min(0.98, base + 0.10 - 0.012 * day_index)
        if rng.random() < fill:
            pool = peds if s.specialty == "pediatrician" else grown
            pat = rng.choice(pool)
            aid = f"A{len(appointments) + 1:05d}"
            appointments.append({"id": aid, "patient_id": pat["id"], "slot_id": s.id, "status": "booked",
                                 "source": rng.choice(["phone", "phone", "online", "front_desk"]),
                                 "created_at": (datetime.fromisoformat(s.start) - timedelta(
                                     days=rng.randint(3, 40))).isoformat(timespec="minutes")})
            status[s.id] = "booked"
        elif rng.random() < 0.03:
            status[s.id] = "blocked"  # doctor's break or a technical reservation
    slot_rows = [{**s.__dict__, "status": status.get(s.id, "free")} for s in slots]

    return {
        "meta": {"seed": seed, "network": NETWORK, "network_phone": NETWORK_PHONE, "first_day": FIRST_DAY.isoformat(),
                 "last_day": LAST_DAY.isoformat(), "timezone": "Europe/Warsaw",
                 "note": "Synthetic data. Jasnolas is a fictional clinic network; all people are invented."},
        "clinics": clinics,
        "specialties": [{"code": c, "name_pl": pl, "name_en": en, "minutes": m, "price_pln": price}
                        for c, pl, en, m, price, _ in SPECIALTIES],
        "doctors": doctors,
        "slots": slot_rows,
        "patients": patients,
        "appointments": appointments,
    }


FILES = ["meta", "clinics", "specialties", "doctors", "slots", "patients", "appointments"]


def _dump(obj) -> str:
    if isinstance(obj, list) and obj and isinstance(obj[0], dict) and len(obj) > 50:
        return "[\n" + ",\n".join(json.dumps(o, ensure_ascii=False, sort_keys=True) for o in obj) + "\n]\n"
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def write(world: dict, out=WORLD_DIR) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for k in FILES:
        (out / f"{k}.json").write_text(_dump(world[k]), encoding="utf-8")


def check(world: dict, out=WORLD_DIR) -> list[str]:
    diffs = []
    for k in FILES:
        p = out / f"{k}.json"
        if not p.exists() or p.read_text(encoding="utf-8") != _dump(world[k]):
            diffs.append(k)
    return diffs


def load(out=WORLD_DIR) -> dict:
    return {k: json.loads((out / f"{k}.json").read_text(encoding="utf-8")) for k in FILES}
