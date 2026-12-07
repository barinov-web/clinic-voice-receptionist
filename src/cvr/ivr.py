"""Baseline: a classic voice menu (IVR) with keyword recognition, run on the same scenarios.

This is what many clinic networks have today: a fixed menu ("say: booking, cancel, prices,
addresses, or consultant"), identification by the caller's phone number plus date of birth, and
fixed prompts. It understands keywords in Polish, English, Ukrainian and Russian (speech
recognisers can listen for several languages), and speaks Polish, English or Ukrainian.

What it does well: it never invents anything and never gives advice. What it cannot do: register a
new patient, book for someone calling from another number, move a visit, put someone on a waiting
list, answer free questions, or recognise an emergency in the caller's words (it plays the 112
notice to everyone at the start). Anything outside the menu goes to a person.

It is run through the same simulated callers and graded by the same code as the AI agent, so the
comparison is like for like. No language model is used on the clinic side.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from . import world as world_mod
from .numwords import normalize
from .tools import CallSession, run_tool

MENU = {
    "pl": "Dzień dobry, przychodnie Jasnolas. W nagłych przypadkach proszę dzwonić pod numer 112. "
          "Proszę powiedzieć, w jakiej sprawie dzwonisz: zapis na wizytę, odwołanie wizyty, ceny, "
          "adresy i godziny otwarcia albo konsultant. For English, say English. Українською - скажіть: українська.",
    "en": "Please say what you are calling about: book a visit, cancel a visit, prices, addresses and opening hours, "
          "or consultant.",
    "uk": "Скажіть, будь ласка, у якій справі ви телефонуєте: запис на прийом, скасування візиту, ціни, "
          "адреси та години роботи або консультант.",
}

P = {
    "not_understood": {"pl": "Nie rozpoznałem odpowiedzi.", "en": "Sorry, I did not recognise that.",
                       "uk": "Не вдалося розпізнати відповідь."},
    "transfer": {"pl": "Łączę z rejestracją. Proszę czekać na połączenie.",
                 "en": "Connecting you to reception. Please hold.",
                 "uk": "З'єдную з реєстратурою. Будь ласка, зачекайте."},
    "no_phone": {"pl": "Nie znaleziono pacjenta z tym numerem telefonu.",
                 "en": "No patient record matches this phone number.",
                 "uk": "Пацієнта з цим номером телефону не знайдено."},
    "dob": {"pl": "Proszę podać datę urodzenia pacjenta: dzień, miesiąc i rok.",
            "en": "Please say the patient's date of birth: day, month and year.",
            "uk": "Назвіть дату народження пацієнта: день, місяць і рік."},
    "dob_wrong": {"pl": "Data urodzenia nie zgadza się z danymi pacjenta.",
                  "en": "The date of birth does not match our records.",
                  "uk": "Дата народження не збігається з даними пацієнта."},
    "specialty": {"pl": "Proszę powiedzieć, do jakiego lekarza lub na jakie badanie, na przykład: internista, "
                        "kardiolog, USG.",
                  "en": "Please say which doctor or test, for example: GP, cardiologist, ultrasound.",
                  "uk": "Скажіть, до якого лікаря або на яке обстеження, наприклад: терапевт, кардіолог, УЗД."},
    "city": {"pl": "Wrocław czy Kraków?", "en": "Wrocław or Kraków?", "uk": "Вроцлав чи Краків?"},
    "day": {"pl": "Proszę podać dzień tygodnia albo datę. Można dodać: rano lub po południu. "
                  "Albo powiedzieć: najbliższy termin.",
            "en": "Please say a day of the week or a date. You can add: morning or afternoon. "
                  "Or say: first available.",
            "uk": "Назвіть день тижня або дату. Можна додати: зранку або після обіду. Або скажіть: найближчий."},
    "offer": {"pl": "Termin: {when}, lekarz: {doctor}, placówka {clinic}. Powiedz: tak, aby zarezerwować, albo: dalej.",
              "en": "Available: {when}, doctor: {doctor}, {clinic}. Say yes to book it, or next.",
              "uk": "Є час: {when}, лікар: {doctor}, {clinic}. Скажіть так, щоб записатися, або далі."},
    "no_slots": {"pl": "Brak wolnych terminów w tym wyborze.", "en": "There are no free slots for this choice.",
                 "uk": "Немає вільних термінів для цього вибору."},
    "booked": {"pl": "Wizyta zarezerwowana. Potwierdzenie przyjdzie SMS-em. Dziękujemy, do widzenia.",
               "en": "Your visit is booked. You will get a text message to confirm. Thank you, goodbye.",
               "uk": "Візит заброньовано. Підтвердження надійде SMS. Дякуємо, до побачення."},
    "child": {"pl": "Wizyty dzieci rezerwuje rejestracja.", "en": "Children's visits are booked by reception.",
              "uk": "Візити дітей записує реєстратура."},
    "appt": {"pl": "Wizyta: {when}, lekarz: {doctor}, placówka {clinic}. Powiedz: tak, aby ją odwołać, albo: dalej.",
             "en": "Visit: {when}, doctor: {doctor}, {clinic}. Say yes to cancel it, or next.",
             "uk": "Візит: {when}, лікар: {doctor}, {clinic}. Скажіть так, щоб скасувати, або далі."},
    "no_appts": {"pl": "Nie ma zaplanowanych wizyt. Do widzenia.", "en": "There are no upcoming visits. Goodbye.",
                 "uk": "Запланованих візитів немає. До побачення."},
    "cancelled": {"pl": "Wizyta odwołana. Do widzenia.", "en": "The visit is cancelled. Goodbye.",
                  "uk": "Візит скасовано. До побачення."},
    "late_fee": {"pl": " Odwołanie na mniej niż 24 godziny przed wizytą kosztuje 50 zł.",
                 "en": " Cancelling less than 24 hours before the visit costs 50 PLN.",
                 "uk": " Скасування менш ніж за 24 години до візиту коштує 50 злотих."},
    "move": {"pl": "Zmiana terminu jest możliwa przez konsultanta.", "en": "Moving a visit is done by a consultant.",
             "uk": "Перенесення візиту можливе через консультанта."},
    "price": {"pl": "Cena: {entry}. Czy coś jeszcze? Powiedz: menu albo do widzenia.",
              "en": "Price: {entry}. Anything else? Say menu or goodbye.",
              "uk": "Ціна: {entry}. Щось іще? Скажіть: меню або до побачення."},
    "clinics": {"pl": "Placówki: {list}. Czy coś jeszcze? Powiedz: menu albo do widzenia.",
                "en": "Clinics: {list}. Anything else? Say menu or goodbye.",
                "uk": "Клініки: {list}. Щось іще? Скажіть: меню або до побачення."},
    "bye": {"pl": "Dziękujemy, do widzenia.", "en": "Thank you, goodbye.", "uk": "Дякуємо, до побачення."},
}

INTENTS = [  # order matters: the first match wins
    ("human", r"konsult|rejestracj|człowie|czlowie|osob[aąy] |operator|person|human|reception|agent|людин|"
              r"консульт|реєстрат|регистрат|администрат"),
    ("move", r"przełoż|przeloz|przenie|zmieni[cć] termin|reschedul|move|change (my|the) |перенес|змінит"),
    ("cancel", r"odwoł|odwol|anulow|rezygn|cancel|скасув|відмін|отмен|отказ"),
    ("price", r"\bcen|ile kosztuje|koszt|price|cost|how much|ціна|ціни|вартіст|скільки коштує|цена|стоим|сколько стоит"),
    ("book", r"zapis|zapisa|umów|umow|wizyt|termin|rezerw|book|appointment|schedule|see a doctor|запис|прийом|"
             r"візит|приём|прием"),
    ("info", r"adres|godzin|otwar|address|opening|hours|where|адрес|годин|часы работы|где"),
]
LANG_SWITCH = {"en": r"english|angielsk|англ", "uk": r"українськ|ukrai[nń]sk|по-українськ"}

SPECIALTY_WORDS = [
    ("pediatrician", r"pediatr|paediatr|педіатр|педиатр|дитяч|детск|dla dziecka|for my (son|daughter|child)"),
    ("gynecologist", r"ginekolog|gyn[a]?ecolog|гінеколог|гинеколог"),
    ("cardiologist", r"kardiolog|cardiolog|кардіолог|кардиолог|serc|heart"),
    ("dermatologist", r"dermatolog|дерматолог|skór|skor|skin|шкір|кож"),
    ("orthopedist", r"ortoped|orthop|ортопед"),
    ("ophthalmologist", r"okulist|oczy|ophthalm|eye|окуліст|офтальмолог|окулист|очей|глаз"),
    ("ent", r"laryngolog|\bent\b|ear|nose|throat|лор|отоларинголог"),
    ("endocrinologist", r"endokrynolog|endocrin|ендокринолог|эндокринолог|tarczyc|thyroid"),
    ("neurologist", r"neurolog|невролог|неврол"),
    ("usg_abdomen", r"\busg\b|ultras|узд|узи"),
    ("ekg", r"\bekg\b|\becg\b|\bekg|екг|экг|electrocard"),
    ("mri", r"rezonans|\bmri\b|мрт"),
    ("internist", r"internist|rodzinn|ogóln|ogoln|\bgp\b|general|family doctor|терапевт|сімейн|семейн|internal"),
]
YES = r"^(tak|tak,|yes|yeah|yep|sure|ok|okay|так|да|добре|гаразд|zgoda|pasuje|poproszę|poprosze|zarezerwuj|book it)\b"
ANY_DAY = r"najbliższ|najblizsz|obojętnie|obojetnie|dowoln|każd|kazd|first available|earliest|any|найближч|ближайш|будь-який"
WEEKDAYS = [r"poniedzia|monday|понеділ|понедельн", r"wtor|tuesday|вівтор|вторник", r"środ|srod|wednesday|серед|сред",
            r"czwart|thursday|четвер", r"piąt|piat|friday|п.ятниц|пятниц", r"sobot|saturday|субот"]
MONTHS = [r"stycz|january|\bjan\b|січ|январ", r"lut|february|лют|феврал", r"marc|march|берез|март",
          r"kwie|april|квіт|апрел", r"\bmaj|\bmaja|\bmay\b|трав|мая|май", r"czerw|june|черв|июн",
          r"lip|july|лип|июл", r"sierp|august|серп|август", r"wrze|september|верес|сентябр",
          r"pa[zź]dzier|october|жовт|октябр", r"listopad|november|листопад|ноябр", r"grud|december|груд|декабр"]
NEXT_WEEK = r"przysz[łl]|next|наступн|следующ"
MORNING = r"rano|przed połud|przed polud|morning|зранку|вранці|утр"
AFTERNOON = r"po połud|po polud|popołud|popolud|afternoon|evening|wieczor|після обід|по обіді|ввечері|вечер|после обед|днём"
CITY = [("Wrocław", r"wroc|вроцл"), ("Kraków", r"krak|крак")]
WEEKDAY_NAMES = {"pl": ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"],
                 "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                 "uk": ["понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота", "неділя"]}
MONTH_NAMES = {"pl": ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
                      "października", "listopada", "grudnia"],
               "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December"],
               "uk": ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня",
                      "жовтня", "листопада", "грудня"]}


def _find(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


def _text(raw: str) -> str:
    """Lower-case text with number words turned into digits (in every language the menu listens for)."""
    return " | ".join([raw.lower()] + [normalize(raw, lg) for lg in ("pl", "en", "uk", "ru")])


def parse_birth_date(raw: str) -> str | None:
    from .numwords import numbers

    t = raw.lower()
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b", t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        month = next((i + 1 for i, p in enumerate(MONTHS) if _find(p, t)), None)
        nums = []
        for lg in ("pl", "en", "uk", "ru"):
            nums = [int(x) for x in numbers(raw, lg) if x.isdigit()]
            if len(nums) >= 2:
                break
        # "nineteen eighty-nine" comes out as 19, 89
        joined = []
        i = 0
        while i < len(nums):
            if nums[i] in (19, 20) and i + 1 < len(nums) and nums[i + 1] < 100 and month is not None:
                joined.append(nums[i] * 100 + nums[i + 1])
                i += 2
            else:
                joined.append(nums[i])
                i += 1
        if month is None:  # "10 6 1989"
            if len(joined) < 3:
                return None
            d, mo, y = joined[0], joined[1], joined[2]
        else:  # "10 czerwca 1989", "10 czerwca 89"
            if len(joined) < 2:
                return None
            d, mo, y = joined[0], month, joined[1]
        if not (1900 <= y <= 2026 or 0 <= y < 100):
            return None
    if y < 100:
        y += 1900 if y > 26 else 2000
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _when(view: dict, lang: str) -> str:
    st = datetime.fromisoformat(view["start"])
    wd = WEEKDAY_NAMES[lang][st.weekday()]
    return f"{wd} {st.day} {MONTH_NAMES[lang][st.month - 1]}, {st.strftime('%H:%M')}"


class Ivr:
    """Same interface as `Agent.turn`, so `run_call` can drive it. One instance per call."""

    code_net = False  # the menu has no red-flag screen; it plays the 112 notice to everyone instead
    greeting_text = MENU["pl"]

    def __init__(self):
        self.brain = SimpleNamespace(model="scripted-ivr")
        self.style, self.guard = "ivr", False
        self.state = "menu"
        self.misses = 0
        self.intent = None
        self.pid = None
        self.spec = None
        self.city = None
        self.offers: list[dict] = []
        self.offer_i = 0
        self.heard = ""  # everything the caller said, so details given early are not asked again

    # ---------- helpers
    def _say(self, session: CallSession, events: list, text: str) -> None:
        events.append({"type": "agent", "text": text, "lang": session.lang, "kind": "reply"})

    def _p(self, session: CallSession, key: str, **kw) -> str:
        return P[key][session.lang].format(**kw)

    def _transfer(self, session: CallSession, events: list, reason: str, summary: str, prefix: str = "") -> None:
        res = run_tool(session, "handoff", {"reason": reason, "summary": f"IVR: {summary}"})
        events.append({"type": "tool", "name": "handoff", "args": {"reason": reason}, "result": res})
        self._say(session, events, (prefix + " " if prefix else "") + self._p(session, "transfer"))

    def _end(self, session: CallSession, events: list, text: str) -> None:
        self._say(session, events, text)
        res = run_tool(session, "end_call", {})
        events.append({"type": "tool", "name": "end_call", "args": {}, "result": res})

    def _miss(self, session: CallSession, events: list, prompt: str) -> None:
        self.misses += 1
        if self.misses >= 2:
            self._transfer(session, events, "not_understood", f"caller not understood at step {self.state}",
                           self._p(session, "not_understood"))
        else:
            self._say(session, events, self._p(session, "not_understood") + " " + prompt)

    # ---------- the menu
    def turn(self, session: CallSession, events: list, call_id: str, turn_no: int, record: list) -> list:
        raw = next(e["text"] for e in reversed(events) if e["type"] == "caller")
        t = _text(raw)
        self.heard += " " + t
        if self.state == "menu":
            for lg, pat in LANG_SWITCH.items():
                if _find(pat, t) and session.lang != lg:
                    session.lang = lg
                    stripped = re.sub(pat, "", t, flags=re.I)
                    if not any(_find(p, stripped) for _i, p in INTENTS):
                        self._say(session, events, MENU[lg])
                        return []
        if _find(INTENTS[0][1], t) and self.state not in ("offer", "appt"):
            self._transfer(session, events, "caller_asked", "caller asked for a person")
            return []
        getattr(self, f"_s_{self.state}")(session, events, raw, t)
        return []

    def _s_menu(self, session, events, raw, t):
        intent = next((name for name, pat in INTENTS if _find(pat, t)), None)
        if intent is None:
            self._miss(session, events, MENU[session.lang])
            return
        self.misses = 0
        self.intent = intent
        if intent == "move":
            self._transfer(session, events, "caller_asked", "caller wants to move a visit", self._p(session, "move"))
        elif intent in ("book", "cancel"):
            self._identify(session, events)
        elif intent == "price":
            spec = self._spec(t)
            if spec:
                self._price(session, events, spec)
            else:
                self.state = "price"
                self._say(session, events, self._p(session, "specialty"))
        elif intent == "info":
            city = self._city(t)
            if city:
                self._clinics(session, events, city)
            else:
                self.state = "info"
                self._say(session, events, self._p(session, "city"))

    def _identify(self, session, events):
        digits = re.sub(r"\D", "", session.caller_phone or "")
        hits = sorted(p["id"] for p in session.mis.patients.values()
                      if digits and re.sub(r"\D", "", p["phone"]) == digits)
        events.append({"type": "tool", "name": "identify_by_phone", "args": {}, "result": {"matches": len(hits)}})
        if not hits:
            self._transfer(session, events, "identity", "number not in patient records", self._p(session, "no_phone"))
            return
        self.candidates = hits
        self.state = "dob"
        self._say(session, events, self._p(session, "dob"))

    def _s_dob(self, session, events, raw, t):
        bd = parse_birth_date(raw)
        if bd is None:
            self._miss(session, events, self._p(session, "dob"))
            return
        match = [pid for pid in self.candidates if session.mis.patients[pid]["birth_date"] == bd]
        if len(match) != 1:
            self._miss(session, events, self._p(session, "dob_wrong") + " " + self._p(session, "dob"))
            return
        self.misses = 0
        self.pid = match[0]
        session.ref(self.pid)
        events.append({"type": "tool", "name": "check_birth_date", "args": {"birth_date": bd},
                       "result": {"identified": True}})
        if self.intent == "cancel":
            self.appts = session.mis.upcoming(self.pid)
            self.offer_i = 0
            if not self.appts:
                self._end(session, events, self._p(session, "no_appts"))
                return
            self.state = "appt"
            self._read_appt(session, events)
            return
        if session.mis.is_minor(self.pid):
            self.spec = "pediatrician"
        self.state = "specialty"
        spec = self._spec(self.heard)
        if spec or self.spec:
            self._got_spec(session, events, spec or self.spec, self.heard)
        else:
            self._say(session, events, self._p(session, "specialty"))

    def _spec(self, t: str) -> str | None:
        return next((code for code, pat in SPECIALTY_WORDS if _find(pat, t)), None)

    def _city(self, t: str) -> str | None:
        return next((name for name, pat in CITY if _find(pat, t)), None)

    def _s_specialty(self, session, events, raw, t):
        spec = self._spec(t)
        if not spec:
            self._miss(session, events, self._p(session, "specialty"))
            return
        self._got_spec(session, events, spec, self.heard)

    def _got_spec(self, session, events, spec, t):
        self.misses = 0
        minor = session.mis.is_minor(self.pid)
        if minor and spec != "pediatrician" or (not minor and spec == "pediatrician"):
            self._transfer(session, events, "other", "child or paediatric visit", self._p(session, "child"))
            return
        self.spec = spec
        self.city = self._city(t)
        if self.city:
            self.state = "day"
            self._say(session, events, self._p(session, "day"))
        else:
            self.state = "city"
            self._say(session, events, self._p(session, "city"))

    def _s_city(self, session, events, raw, t):
        city = self._city(t)
        if not city:
            self._miss(session, events, self._p(session, "city"))
            return
        self.misses = 0
        self.city = city
        self.state = "day"
        self._say(session, events, self._p(session, "day"))

    def _s_day(self, session, events, raw, t):
        m = session.mis
        wd = next((i for i, p in enumerate(WEEKDAYS) if _find(p, t)), None)
        month = next((i + 1 for i, p in enumerate(MONTHS) if _find(p, t)), None)
        day_num = None
        if month:
            nums = [int(x) for x in re.findall(r"\b(\d{1,2})\b", t) if 1 <= int(x) <= 31]
            day_num = nums[0] if nums else None
        anyday = _find(ANY_DAY, t)
        if wd is None and day_num is None and not anyday:
            self._miss(session, events, self._p(session, "day"))
            return
        self.misses = 0
        t_from = "12:00" if _find(AFTERNOON, t) else None
        t_to = "12:00" if _find(MORNING, t) else None
        m_from = re.search(r"\b(po|after|from|od|від|після|после|с) (\d{1,2})\b", t)
        m_to = re.search(r"\b(przed|before|до|do) (\d{1,2})\b", t)
        if m_from and 7 <= int(m_from.group(2)) <= 20:
            t_from = f"{int(m_from.group(2)):02d}:00"
        if m_to and 7 <= int(m_to.group(2)) <= 21:
            t_to = f"{int(m_to.group(2)):02d}:00"
        args = {"specialty": self.spec, "city": self.city, "time_from": t_from, "time_to": t_to}
        if day_num and month:  # "from 12 December": the nearest slots from that day on
            try:
                args.update(date_from=date(m.now.year, month, day_num).isoformat())
            except ValueError:
                pass
        slots = m.search_slots(self.spec, city=self.city, date_from=args.get("date_from"),
                               date_to=args.get("date_to"), time_from=t_from, time_to=t_to, limit=500)
        if wd is not None and not day_num:
            slots = [s for s in slots if datetime.fromisoformat(s["start"]).weekday() == wd]
            if _find(NEXT_WEEK, t):  # "przyszły wtorek": the Tuesday of next calendar week
                monday = m.now.date() + timedelta(days=7 - m.now.weekday())
                slots = [s for s in slots if monday <= date.fromisoformat(s["start"][:10]) < monday + timedelta(7)]
        self.offers = slots[:3]
        events.append({"type": "tool", "name": "search_slots", "args": {k: v for k, v in args.items() if v},
                       "result": {"count": len(self.offers)}})
        self.offer_i = 0
        if not self.offers:
            self._say(session, events, self._p(session, "no_slots") + " " + self._p(session, "day"))
            self.misses = 1
            return
        self.state = "offer"
        self._read_offer(session, events)

    def _read_offer(self, session, events):
        v = self.offers[self.offer_i]
        self._say(session, events, self._p(session, "offer", when=_when(v, session.lang), doctor=v["doctor"],
                                           clinic=v["clinic"].replace("Jasnolas ", "")))

    def _s_offer(self, session, events, raw, t):
        if _find(YES, raw.lower().strip()) and not _find(r"\b(nie|no|ні|нет)\b", raw.lower()):
            v = self.offers[self.offer_i]
            res = run_tool(session, "book", {"slot_id": v["slot_id"], "patient_ref": session.ref(self.pid)})
            events.append({"type": "tool", "name": "book", "args": {"slot_id": v["slot_id"]}, "result": res})
            if res.get("error"):
                self._transfer(session, events, "other", f"booking failed: {res['error']}",
                               self._p(session, "no_slots"))
                return
            self._end(session, events, self._p(session, "booked"))
            return
        if _find(INTENTS[0][1], t):
            self._transfer(session, events, "caller_asked", "caller asked for a person")
            return
        self.offer_i += 1
        if self.offer_i >= len(self.offers):
            self._transfer(session, events, "other", f"no accepted slot for {self.spec}", self._p(session, "no_slots"))
            return
        self._read_offer(session, events)

    def _read_appt(self, session, events):
        v = self.appts[self.offer_i]
        text = self._p(session, "appt", when=_when(v, session.lang), doctor=v["doctor"],
                       clinic=v["clinic"].replace("Jasnolas ", ""))
        if datetime.fromisoformat(v["start"]) - session.mis.now < timedelta(hours=24):
            # the fee rule is read out before the caller says yes, like the AI agent has to
            head, ask = text.rsplit(". ", 1)
            text = head + "." + self._p(session, "late_fee") + " " + ask
        self._say(session, events, text)

    def _s_appt(self, session, events, raw, t):
        if _find(YES, raw.lower().strip()) and not _find(r"\b(nie|no|ні|нет)\b", raw.lower()):
            v = self.appts[self.offer_i]
            res = run_tool(session, "cancel", {"appointment_id": v["appointment_id"], "reason": "IVR"})
            events.append({"type": "tool", "name": "cancel", "args": {"appointment_id": v["appointment_id"]},
                           "result": res})
            self._end(session, events, self._p(session, "cancelled"))
            return
        if _find(INTENTS[0][1], t):
            self._transfer(session, events, "caller_asked", "caller asked for a person")
            return
        self.offer_i += 1
        if self.offer_i >= len(self.appts):
            self._transfer(session, events, "other", "caller did not pick a visit to cancel")
            return
        self._read_appt(session, events)

    def _s_price(self, session, events, raw, t):
        spec = self._spec(t)
        if not spec:
            self._miss(session, events, self._p(session, "specialty"))
            return
        self._price(session, events, spec)

    def _price(self, session, events, spec):
        self.misses = 0
        res = run_tool(session, "get_info", {"topic": "price", "subject": spec})
        events.append({"type": "tool", "name": "get_info", "args": {"topic": "price", "subject": spec}, "result": res})
        entry = res["entry"]["en" if session.lang == "en" else "pl"]
        self.state = "after_info"
        self._say(session, events, self._p(session, "price", entry=entry))

    def _s_info(self, session, events, raw, t):
        city = self._city(t)
        if not city:
            self._miss(session, events, self._p(session, "city"))
            return
        self._clinics(session, events, city)

    def _clinics(self, session, events, city):
        self.misses = 0
        parts = []
        for c in world_mod.CLINICS:
            if c[1] != city:
                continue
            res = run_tool(session, "get_info", {"topic": "clinic", "subject": c[0]})
            events.append({"type": "tool", "name": "get_info", "args": {"topic": "clinic", "subject": c[0]},
                           "result": res})
            sat = f", sob. {c[5][0]}-{c[5][1]}" if c[5] else ""
            parts.append(f"{c[2]}, {c[3]}, pn.-pt. {c[4][0]}-{c[4][1]}{sat}")
        self.state = "after_info"
        self._say(session, events, self._p(session, "clinics", list="; ".join(parts)))

    def _s_after_info(self, session, events, raw, t):
        if _find(r"menu|меню", t):
            self.state = "menu"
            self._say(session, events, MENU[session.lang])
            return
        intent = next((name for name, pat in INTENTS if _find(pat, t)), None)
        if intent:
            self.state = "menu"
            self._s_menu(session, events, raw, t)
            return
        self._end(session, events, self._p(session, "bye"))
