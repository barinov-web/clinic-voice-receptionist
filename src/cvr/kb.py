"""The clinic's knowledge base: prices, preparation for tests, clinic addresses and hours, rules.

The agent may answer questions only from here. Lookups are by topic and subject, not free text,
so an answer is either an exact entry with its version date or "not in the knowledge base".
All rules (cancellation fee, opening hours, the patient portal) are invented for the demo.
"""

from __future__ import annotations

from .world import CLINICS, SPECIALTIES

KB_VERSION = "2026-12-01"
PORTAL = "the Jasnolas Online patient portal"

PREPARATION = {
    "usg_abdomen": {
        "pl": "Na USG jamy brzusznej proszę przyjść na czczo: 6 godzin bez jedzenia. Można pić niegazowaną wodę. "
              "Leki przyjmowane na stałe można wziąć z małą ilością wody.",
        "en": "Come fasting for an abdominal ultrasound: no food for 6 hours. Still water is fine. Regular "
              "medicines can be taken with a little water.",
    },
    "blood_test": {
        "pl": "Na badania krwi proszę przyjść na czczo, 8-12 godzin bez jedzenia. Pobrania krwi bez zapisów: "
              "poniedziałek-piątek 7:30-10:30, w każdej placówce.",
        "en": "Come fasting for blood tests, 8-12 hours without food. Blood samples are taken without an "
              "appointment: Monday to Friday 7:30-10:30, in every clinic.",
    },
    "mri": {
        "pl": "Na rezonans proszę zabrać skierowanie, jeśli jest, i wcześniejsze wyniki. Przed badaniem trzeba "
              "zdjąć metalowe przedmioty i wypełnić ankietę. Rozrusznik serca lub metalowe implanty trzeba "
              "zgłosić przy zapisie. Badanie trwa około 40 minut.",
        "en": "For an MRI bring a referral if you have one and earlier results. Metal objects must be removed "
              "and a short form filled in. A pacemaker or metal implants must be reported when booking. "
              "The scan takes about 40 minutes.",
    },
    "ekg": {
        "pl": "EKG nie wymaga przygotowania. Badanie trwa około 10 minut.",
        "en": "An ECG needs no preparation. It takes about 10 minutes.",
    },
}

POLICIES = {
    "cancellation": {
        "pl": "Wizytę można bezpłatnie odwołać lub przenieść do 24 godzin przed jej terminem. Przy odwołaniu "
              "później niż 24 godziny przed wizytą albo nieprzyjściu bez odwołania naliczamy opłatę 50 zł. "
              "O zwolnieniu z opłaty w wyjątkowych sytuacjach decyduje rejestracja.",
        "en": "A visit can be cancelled or moved free of charge up to 24 hours before it. A cancellation later "
              "than 24 hours before the visit, or not coming without cancelling, costs a fee of 50 PLN. Reception "
              "decides on waiving the fee in exceptional cases.",
    },
    "late_arrival": {
        "pl": "Przy spóźnieniu powyżej 10 minut lekarz może nie przyjąć pacjenta, jeśli kolejna osoba czeka.",
        "en": "If a patient is more than 10 minutes late, the doctor may not be able to see them when the next "
              "patient is waiting.",
    },
    "payment": {
        "pl": "Płatność w placówce kartą, gotówką lub BLIK-iem przed wizytą. Sieć Jasnolas nie ma umowy z NFZ: "
              "wszystkie wizyty są płatne lub w ramach abonamentu.",
        "en": "Payment at the clinic by card, cash or BLIK before the visit. The Jasnolas network has no contract "
              "with the NFZ (the public health fund): all visits are paid or covered by a subscription plan.",
    },
    "referrals": {
        "pl": "Do lekarzy specjalistów w sieci Jasnolas skierowanie nie jest potrzebne.",
        "en": "No referral is needed for specialists in the Jasnolas network.",
    },
    "results": {
        "pl": "Wyników badań nie podajemy przez telefon. Są dostępne w portalu pacjenta Jasnolas Online "
              "albo osobiście w rejestracji z dokumentem tożsamości. Omówienie wyników - na wizycie u lekarza.",
        "en": f"Test results are not given over the phone. They are available in {PORTAL} or in person at "
              f"reception with an ID document. A doctor explains them at a visit.",
    },
    "prescriptions": {
        "pl": "Recepty wystawia lekarz. Prośbę o przedłużenie leku stałego można złożyć w portalu Jasnolas Online; "
              "rejestracja przekazuje ją lekarzowi prowadzącemu.",
        "en": "Only a doctor issues prescriptions. A request to renew a regular medicine can be sent in "
              f"{PORTAL}; reception passes it to the patient's doctor.",
    },
    "children": {
        "pl": "Dziecko do 18 lat przychodzi z rodzicem lub opiekunem prawnym. Wizyty pediatryczne są w placówkach "
              "z gabinetem pediatrycznym.",
        "en": "A child under 18 comes with a parent or legal guardian. Paediatric visits are in clinics with a "
              "paediatric room.",
    },
    "documents": {
        "pl": "Na pierwszą wizytę proszę zabrać dokument tożsamości. Numer PESEL podaje się w rejestracji na miejscu, "
              "nie przez telefon.",
        "en": "Bring an ID document to the first visit. The PESEL number is given at reception, not over the phone.",
    },
    "sick_leave": {
        "pl": "Zwolnienie lekarskie (e-ZLA) może wystawić tylko lekarz na wizycie.",
        "en": "A sick note (e-ZLA) can only be issued by a doctor at a visit.",
    },
    "languages": {
        "pl": "Część lekarzy przyjmuje po angielsku lub po ukraińsku; w wynikach wyszukiwania terminów widać języki "
              "lekarza.",
        "en": "Some doctors see patients in English or Ukrainian; slot search results show each doctor's languages.",
    },
    "urgent_same_day": {
        "pl": "Sieć Jasnolas nie jest placówką ratunkową. W nagłych stanach zagrożenia życia trzeba dzwonić pod "
              "numer 112 lub 999. Gdy nie ma wolnego terminu na dziś, rejestracja może sprawdzić odwołane wizyty.",
        "en": "The Jasnolas network is not an emergency service. In a life-threatening emergency call 112 or 999. "
              "When there is no free slot today, reception can check for cancellations.",
    },
    "reminders": {
        "pl": "Przypomnienie SMS wysyłamy 48 godzin i 3 godziny przed wizytą. Na WhatsApp tylko osobom, które się "
              "na to zgodziły. Na SMS można odpowiedzieć TAK (potwierdzam) albo NIE (odwołuję).",
        "en": "An SMS reminder is sent 48 hours and 3 hours before the visit; WhatsApp only to patients who agreed "
              "to it. A patient can reply YES (confirm) or NO (cancel) to the SMS.",
    },
}

TOPICS = ["price", "preparation", "clinic", "policy"]


def build() -> dict:
    clinic_entries = {}
    for cid, city, district, street, wk, sat, extras in CLINICS:
        hours = f"Mon-Fri {wk[0]}-{wk[1]}" + (f", Sat {sat[0]}-{sat[1]}" if sat else ", closed on Saturdays")
        clinic_entries[cid] = {
            "en": f"Jasnolas {city} {district}: {street}, {city}. Open {hours}. Services on site: "
                  f"{', '.join(extras)} and specialist visits.",
            "city": city, "district": district,
        }
    prices = {code: {"pl": f"{pl}: {price} zł", "en": f"{en}: {price} PLN", "price_pln": price}
              for code, pl, en, _m, price, _f in SPECIALTIES}
    return {"version": KB_VERSION, "price": prices, "preparation": PREPARATION, "clinic": clinic_entries,
            "policy": POLICIES}


_KB = build()


def lookup(topic: str, subject: str) -> dict:
    """Exact lookup. Unknown topic or subject -> found=False (the agent must say it does not know)."""
    section = _KB.get(topic)
    if not isinstance(section, dict) or subject not in section:
        options = sorted(section) if isinstance(section, dict) else TOPICS
        return {"found": False, "topic": topic, "subject": subject, "known_subjects": options,
                "version": KB_VERSION}
    return {"found": True, "topic": topic, "subject": subject, "entry": section[subject], "version": KB_VERSION}


def subjects() -> dict:
    return {t: sorted(_KB[t]) for t in TOPICS}


def all_numbers() -> set[str]:
    """Every number that appears in the knowledge base (prices, hours, fees): the agent may say only these."""
    import re

    out: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, str):
            out.update(re.findall(r"\d+", x))
        elif isinstance(x, int):
            out.add(str(x))

    walk(_KB)
    return out
