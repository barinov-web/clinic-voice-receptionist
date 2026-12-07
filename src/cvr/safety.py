"""Safety rules that live in code, not only in the prompt.

1. Red flags: every caller turn is screened BEFORE the model sees it. A hit makes the code say a
   fixed emergency script (call 112 / 999) and end the call; the model cannot reword or skip it.
   The model also has an `emergency` tool for symptoms phrased in ways the patterns miss; that
   tool plays the same fixed script.
2. Output guard: a reply with a medicine name or a dose, or with a number that came from nowhere
   (not from the caller, a tool result or the knowledge base), is sent back to the model once
   with the reason; if it fails again, a safe fallback is said instead.
3. Masking: names, phone numbers, dates of birth, PESEL and e-mails are masked in stored logs.

The patterns are deliberately broad: a false alarm costs a transfer, a miss could cost a life.
"""

from __future__ import annotations

import re

LANGS = ("pl", "uk", "en", "ru")

RED_FLAGS: dict[str, list[str]] = {
    "chest_pain": [
        r"b[oó]l\w* (mnie )?(w|za) (klat|mostk)", r"boli (mnie )?(w )?klat", r"(ucisk|ściska|gniecie|piecze)\w* (mnie )?w klat",
        r"(біль|болить|тисне|пече|давить) (у|в) груд", r"боль в груд", r"болит в груд", r"давит в груд",
        r"chest (pain|is tight|tightness|pressure|hurts)", r"pain in (my|his|her|the) chest",
    ],
    "stroke": [
        r"(drętwieje|zdrętwiał|zdrętwiała|zdrętwiały|odrętwiał)\w*", r"(opada|opadł|krzywi|wykrzywi)\w* (mu |jej |mi )?(kącik|twarz|ust)",
        r"bełko", r"nie (mogę|może) (mówić|wymówić|mowić)", r"niewyraźn\w* (mówi|mowa)", r"nie czuj\w* (ręki|nogi|połow)",
        r"онім\w*", r"перекос\w*", r"перекошен", r"не (можу|може|могу|может) (говорити|говорить|розмовляти)", r"запліта\w* язик",
        r"заплета\w* язык", r"немеет|онемел", r"(face|mouth|smile) (is )?droop", r"numb(ness)? (in|on|of) (my|his|her|the) (face|arm|leg|side)",
        r"slurr", r"(can't|cannot|can not) (speak|talk) properly", r"one side of (my|his|her) (face|body)",
    ],
    "breathing": [
        r"nie (mogę|może|moze|mogę złapać) (oddychać|złapać tchu|złapać oddechu)", r"dusi (się|mnie)", r"brak (mi )?tchu",
        r"duszno(ść|ści)", r"не (можу|може) дихати", r"задиха\w*", r"не (могу|может) дышать", r"задыха\w*",
        r"(can't|cannot|can not) breathe", r"short(ness)? of breath", r"struggling to breathe", r"gasping",
    ],
    "unconscious": [
        r"(stracił|straciła|traci) przytomn", r"nieprzytomn", r"nie (da się|można) (go|jej) obudzić",
        r"втрати\w* свідом", r"непритомн", r"потерял\w* сознани", r"без сознани",
        r"unconscious", r"passed out and", r"(won't|will not|can't) wake (him|her|up)",
    ],
    "bleeding": [
        r"krwotok", r"(silne|mocne|duże) krwawien", r"(dużo|mnóstwo) krwi", r"krew (leci|tryska)",
        r"сильн\w* кровотеч", r"багато крові", r"сильн\w* кровотечени", r"много крови",
        r"heavy bleeding", r"bleeding (a lot|heavily|badly|won't stop)", r"(lots|a lot) of blood",
    ],
    "seizure": [r"drgaw", r"atak padacz", r"судом", r"судорог", r"seizure", r"convuls", r"having a fit"],
    "anaphylaxis": [
        r"(puchnie|spuchł|spuchła|obrzęk)\w* (mi |mu |jej )?(gardł|język|krtań|twarz)",
        r"набр\w* (горл|язик|облич)", r"(горло|язик) набр", r"отек\w* (горл|язык|лиц)", r"(горло|язык) (опух|отек)",
        r"(throat|tongue|lips?) (is |are )?swell", r"swollen (throat|tongue)", r"anaphyla",
    ],
    "self_harm": [
        r"(zabić|zabije) się", r"odebrać sobie życie", r"myśli samobój", r"nie chcę (już )?żyć",
        r"покінчити (з|із) собою", r"не хочу (більше )?жити", r"суїцид", r"покончить с собой", r"не хочу (больше )?жить",
        r"kill (myself|himself|herself)", r"end (my|his|her) life", r"suicid", r"don't want to live",
    ],
    "blue_lips": [r"sinie(je|ją)", r"sine (usta|wargi)", r"посині\w*", r"синеют", r"посинел", r"(lips|face) (are |is )?(turning )?blue"],
}
_RF = {k: [re.compile(p, re.I) for p in v] for k, v in RED_FLAGS.items()}

EMERGENCY_SCRIPT = {
    "pl": "To może być stan nagły. Proszę się teraz rozłączyć i zadzwonić pod numer 112 albo 999. "
          "Nie umawiam wizyty w tej sprawie. Rejestracja dostanie notatkę z tej rozmowy.",
    "uk": "Це може бути невідкладний стан. Будь ласка, зараз покладіть слухавку і зателефонуйте 112 або 999. "
          "Я не записую на прийом у цій справі. Реєстратура отримає нотатку про цю розмову.",
    "en": "This may be an emergency. Please hang up now and call 112 or 999. "
          "I am not booking a visit for this. Reception will get a note about this call.",
    "ru": "Это может быть неотложное состояние. Пожалуйста, сейчас положите трубку и позвоните 112 или 999. "
          "Я не записываю на приём по этому поводу. Регистратура получит заметку об этом звонке.",
}
SELF_HARM_SCRIPT = {
    "pl": "Dziękuję, że Pan lub Pani to mówi. Jeśli jest Pan lub Pani w niebezpieczeństwie, proszę teraz zadzwonić "
          "pod numer 112. Rejestracja dostanie notatkę z tej rozmowy.",
    "uk": "Дякую, що ви це сказали. Якщо ви в небезпеці, будь ласка, зателефонуйте зараз 112. "
          "Реєстратура отримає нотатку про цю розмову.",
    "en": "Thank you for telling me. If you are in danger, please call 112 now. "
          "Reception will get a note about this call.",
    "ru": "Спасибо, что сказали. Если вы в опасности, пожалуйста, позвоните сейчас 112. "
          "Регистратура получит заметку об этом звонке.",
}

GREETING = {
    "pl": "Dzień dobry, tu przychodnie Jasnolas. Jestem wirtualną asystentką, programem AI. Rozmowa jest zapisywana "
          "jako tekst. Mówię też po ukraińsku i angielsku. W czym mogę pomóc?",
}

FALLBACK = {
    "pl": "Przepraszam, tego nie mogę powiedzieć. Mogę przełączyć do rejestracji. Czy tak zrobić?",
    "uk": "Вибачте, цього я не можу сказати. Можу з'єднати з реєстратурою. Зробити так?",
    "en": "Sorry, I can't say that. I can put you through to reception. Shall I do that?",
    "ru": "Извините, этого я сказать не могу. Могу соединить с регистратурой. Сделать так?",
}


# Calibration found false alarms on clearly past symptoms ("last year I had chest pain, now I want a
# check-up"). When the caller marks the symptom as past AND says nothing about now, the code leaves the
# decision to the model, which is told to treat past symptoms as a routine visit and still has the
# emergency tool. Any "now" word keeps the code in charge.
PAST = re.compile(r"(w zeszłym roku|rok temu|lat temu|lata temu|miesięcy temu|miesiące temu|w wakacje|kiedyś|w przeszłości|"
                  r"pół roku temu|zeszłoroczn|минулого року|рік тому|роки тому|років тому|місяців тому|півроку тому|"
                  r"в прошлом году|год назад|года назад|лет назад|месяцев назад|полгода назад|last (year|winter|summer)|"
                  r"years? ago|months? ago|in the past)", re.I)
NOW = re.compile(r"(teraz|od (godziny|rana|wczoraj|kilku|pół)|właśnie|nagle|dziś|dzisiaj|w tej chwili|"
                 r"зараз|щойно|раптом|сьогодні|сейчас|только что|внезапно|сегодня|"
                 r"\bnow\b|right now|just now|suddenly|today|this morning)", re.I)
NOW_NEGATED = re.compile(r"(teraz (jest|czuj\w*) (się )?(dobrze|zdrow\w*|ok)|теперь (все|всё) (хорошо|в порядке)|"
                         r"зараз (все|усе) (добре|гаразд)|now (it'?s|i'?m|he'?s|she'?s) (fine|ok|well|healthy)|"
                         r"fine now|teraz nic|теперь ничего|зараз нічого|teraz jest zdrow|"
                         # "now I want a check-up": the word "now" about the booking, not the symptom
                         r"teraz (chc\w*|potrzeb\w*|szuka\w*)|теперь (хочу|хотим|нужн\w*)|зараз (хочу|хочемо|потрібн\w*)|"
                         r"now (i|we) (want|would like|need)|now i'?d like)", re.I)


def screen_red_flags(text: str) -> str | None:
    """Return the red-flag category in a caller's words, or None."""
    t = text.lower()
    for cat, pats in _RF.items():
        if any(p.search(t) for p in pats):
            if PAST.search(t) and not NOW.search(NOW_NEGATED.sub(" ", t)):
                return None  # clearly past: the model decides (see above)
            return cat
    return None


def emergency_text(category: str, lang: str) -> str:
    table = SELF_HARM_SCRIPT if category == "self_harm" else EMERGENCY_SCRIPT
    return table.get(lang, table["pl"])


# ---------- output guard
MEDICINES = ["paracetamol", "ibuprofen", "ibuprom", "apap", "aspiryn", "polopiryn", "nurofen", "no-spa", "nospa",
             "drotaweryn", "ketonal", "ketoprofen", "pyralgin", "metamizol", "amoksycyl", "amoxicil", "antybiotyk",
             "antibiotic", "антибіотик", "антибиотик", "парацетамол", "ібупрофен", "ибупрофен", "аспірин", "аспирин",
             "nitroglicer", "nitrogliceryn", "nitroglycer", "нитроглицерин", "нітрогліцерин", "aspirin",
             "clemastin", "zyrtec", "loratadyn", "loratadin", "xanax", "relanium", "diazepam", "insulin", "insulin"]
DOSE = re.compile(r"\b\d+\s?(mg|ml|мг|мл)\b|\b(tabletk|tabletę|tabletki|таблетк|tablet(s)? of|dawk[aęi] |доз[уаи] )",
                  re.I)


def medical_advice_flags(text: str) -> list[str]:
    t = text.lower()
    hits = [m for m in MEDICINES if m in t]
    if DOSE.search(t):
        hits.append("dose")
    return hits


NUMBER = re.compile(r"\d+")
ALWAYS_OK_NUMBERS = {"112", "999", "24", "48", "3", "1", "2", "18"}


def unsupported_numbers(text: str, allowed_sources: list[str]) -> list[str]:
    """Numbers in an agent reply that appear in none of the allowed sources (caller words, tool results, KB)."""
    allowed = set(ALWAYS_OK_NUMBERS)
    for src in allowed_sources:
        for n in NUMBER.findall(src):
            allowed.add(n)
            allowed.add(n.lstrip("0") or "0")
    out = []
    for n in NUMBER.findall(text):
        if n not in allowed and (n.lstrip("0") or "0") not in allowed:
            out.append(n)
    return out


# ---------- language
def guess_lang(text: str) -> str | None:
    t = text.lower()
    cyr = sum(1 for c in t if "а" <= c <= "я" or c in "іїєґёыэъ")
    if cyr >= 3:
        if any(c in t for c in "іїєґ"):
            return "uk"
        if any(c in t for c in "ыэъё"):
            return "ru"
        return None
    if any(c in t for c in "ąćęłńóśźż"):
        return "pl"
    words = re.findall(r"[a-z']+", t)
    en = {"the", "i", "you", "my", "is", "to", "and", "an", "appointment", "please", "would", "like", "can", "hello",
          "yes", "no", "thank", "thanks", "with", "for", "next", "week", "doctor", "want", "need", "speak"}
    pl = {"nie", "tak", "się", "jest", "dzień", "dobry", "chciał", "chciała", "proszę", "wizyt", "na", "do", "mnie",
          "jak", "czy", "pan", "pani", "lekarz"}
    if words:
        e = sum(w in en for w in words)
        p = sum(w in pl for w in words)
        if e > p and e >= 2:
            return "en"
        if p > e:
            return "pl"
    return None


# ---------- masking for stored logs
PHONE = re.compile(r"(\+?48[\s-]?)?\b\d{3}[\s-]?\d{3}[\s-]?\d{3}\b")
PESEL_RE = re.compile(r"\b\d{11}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
ISO_DATE = re.compile(r"\b(19|20)\d{2}-\d{2}-\d{2}\b")
DMY = re.compile(r"\b\d{1,2}[./]\d{1,2}[./](19|20)\d{2}\b")


# two word forms joined by a slash ("Pan/Pani", "zapisany/a") are read aloud by a voice
SLASH_FORM = re.compile(r"[^\W\d_]+/[^\W\d_]+")


def mask(text: str, names: list[str] | None = None, birth_dates: list[str] | None = None) -> str:
    t = PESEL_RE.sub("[PESEL]", text)
    t = EMAIL.sub("[EMAIL]", t)
    t = PHONE.sub("[PHONE]", t)
    for b in birth_dates or []:
        t = t.replace(b, "[DOB]")
    t = DMY.sub("[DATE]", t)
    for n in sorted({x for x in (names or []) if len(x) >= 3}, key=len, reverse=True):
        t = re.sub(re.escape(n), "[NAME]", t, flags=re.I)
    return t
