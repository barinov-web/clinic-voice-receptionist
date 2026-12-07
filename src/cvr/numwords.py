"""Spelled-out numbers to digits, for fair speech-recognition scoring.

Whisper writes some numbers as words and some as digits, and the reference text (written by a language
model playing the caller) mixes both. Before the two sides are compared, ``normalize`` turns every
spelled-out number (cardinal or ordinal, any case or gender) into digits.

Supported languages: ``pl``, ``uk``, ``ru``, ``en``.

What ``normalize`` does:
- lowercases, removes punctuation, collapses spaces; times like ``9:20`` become ``9 20``;
- strips diacritics from LATIN letters only (Polish ``ł`` becomes ``l``, ``ą`` becomes ``a``), so the whole
  output is diacritic-free Latin for every language; Cyrillic stays Cyrillic (``ё`` is folded to ``е``);
- drops apostrophes, so ``п'ять``, ``п’ять`` and ``пять`` are the same word;
- joins consecutive number words that form one number ("dwadzieścia trzy" -> "23", "two thousand and
  four" -> "2004"). A number never absorbs a word of the same or a higher magnitude, so dictated
  sequences stay separate: "dziewięć dziewięć dziewięć" -> "9 9 9", "nineteen seventy-one" -> "19 71",
  "o piętnastej trzydzieści" -> "o 15 30";
- leaves month names and every other word as they are (apart from the folding above).

English "oh" becomes 0 only between two other number tokens (phone dictation).
"""

from __future__ import annotations

import re
import unicodedata

__all__ = ["normalize", "numbers"]

LANGS = ("pl", "uk", "ru", "en")

_DROP_CHARS = str.maketrans("", "", "'’ʼ`‘ʹ")


def _fold(text: str) -> str:
    """Lowercase, drop apostrophes, strip diacritics from Latin letters only, fold ё to е."""
    text = unicodedata.normalize("NFC", text).lower().translate(_DROP_CHARS).replace("ё", "е")
    out = []
    for ch in text:
        if ch == "ł":
            ch = "l"
        elif ord(ch) < 0x250:
            ch = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        out.append(ch)
    return "".join(out)


# --- number categories (slots) ------------------------------------------------------------------
# Z zero, U unit 1-9, T teen 10-19, D tens 20-90, H hundreds 100-900, K thousand (1000),
# F "full" thousands such as 2000 (dwutysięczny), M English "hundred" (a multiplier).
def _cat(value: int) -> str:
    if value == 0:
        return "Z"
    if value < 10:
        return "U"
    if value < 20:
        return "T"
    if value < 100:
        return "D"
    if value < 1000:
        return "H"
    return "K" if value == 1000 else "F"


# Which slot may directly precede a given slot inside one number (None = start of a number).
_FOLLOWS: dict[str, set[str | None]] = {
    "H": {None, "K"},
    "T": {None, "K", "H"},
    "D": {None, "K", "H"},
    "U": {None, "K", "H", "D"},
    "M": {None, "U", "T", "D"},
    "K": {None, "U", "T", "D", "H"},
    "F": {None},
    "Z": {None},
}

Table = dict[str, tuple[int, str]]


def _make_table(card: dict[int, str], stems: dict[int, str], hard: str, soft: str) -> Table:
    """Build word -> (value, slot). ``stems`` marks soft-declension stems with a trailing ``*``."""
    table: Table = {}
    for value, forms in card.items():
        for form in forms.split():
            table[_fold(form)] = (value, _cat(value))
    hard_ends, soft_ends = hard.split(), soft.split()
    for value, stem in stems.items():
        ends = soft_ends if stem.endswith("*") else hard_ends
        for end in ends:
            table[_fold(stem.rstrip("*") + end)] = (value, _cat(value))
    return table


# --- Polish ---------------------------------------------------------------------------------------
_PL_CARD = {
    0: "zero zera",
    1: "jeden jedna jedno jedną jednego jednej jednemu jednym jedni",
    2: "dwa dwie dwu dwóch dwom dwoma dwaj",
    3: "trzy trzech trzem trzema",
    4: "cztery czterech czterem czterema",
    5: "pięć pięciu pięcioma",
    6: "sześć sześciu sześcioma",
    7: "siedem siedmiu siedmioma",
    8: "osiem ośmiu ośmioma",
    9: "dziewięć dziewięciu dziewięcioma",
    10: "dziesięć dziesięciu",
    11: "jedenaście jedenastu",
    12: "dwanaście dwunastu",
    13: "trzynaście trzynastu",
    14: "czternaście czternastu",
    15: "piętnaście piętnastu",
    16: "szesnaście szesnastu",
    17: "siedemnaście siedemnastu",
    18: "osiemnaście osiemnastu",
    19: "dziewiętnaście dziewiętnastu",
    20: "dwadzieścia dwudziestu",
    30: "trzydzieści trzydziestu",
    40: "czterdzieści czterdziestu",
    50: "pięćdziesiąt pięćdziesięciu",
    60: "sześćdziesiąt sześćdziesięciu",
    70: "siedemdziesiąt siedemdziesięciu",
    80: "osiemdziesiąt osiemdziesięciu",
    90: "dziewięćdziesiąt dziewięćdziesięciu",
    100: "sto stu",
    200: "dwieście dwustu",
    300: "trzysta trzystu",
    400: "czterysta czterystu",
    500: "pięćset pięciuset",
    600: "sześćset sześciuset",
    700: "siedemset siedmiuset",
    800: "osiemset ośmiuset",
    900: "dziewięćset dziewięciuset",
    1000: "tysiąc tysiące tysięcy tysiąca tysiącu tysiącami",
}
_PL_STEMS = {
    1: "pierwsz", 2: "drug*", 3: "trzec*", 4: "czwart", 5: "piąt", 6: "szóst", 7: "siódm", 8: "ósm",
    9: "dziewiąt", 10: "dziesiąt", 11: "jedenast", 12: "dwunast", 13: "trzynast", 14: "czternast",
    15: "piętnast", 16: "szesnast", 17: "siedemnast", 18: "osiemnast", 19: "dziewiętnast",
    20: "dwudziest", 30: "trzydziest", 40: "czterdziest", 50: "pięćdziesiąt", 60: "sześćdziesiąt",
    70: "siedemdziesiąt", 80: "osiemdziesiąt", 90: "dziewięćdziesiąt",
    100: "setn", 200: "dwusetn", 300: "trzysetn", 400: "czterysetn", 500: "pięćsetn", 600: "sześćsetn",
    700: "siedemsetn", 800: "osiemsetn", 900: "dziewięćsetn", 1000: "tysięczn", 2000: "dwutysięczn",
}

# --- Ukrainian ------------------------------------------------------------------------------------
_UK_CARD = {
    0: "нуль нуля нулю",
    1: "один одна одне одного одній одному одну одним одні",
    2: "два дві двох двом двома",
    3: "три трьох трьом трьома",
    4: "чотири чотирьох чотирьом чотирма",
    5: "п'ять п'яти п'ятьох",
    6: "шість шести шістьох",
    7: "сім семи сімох",
    8: "вісім восьми",
    9: "дев'ять дев'яти",
    10: "десять десяти",
    11: "одинадцять одинадцяти",
    12: "дванадцять дванадцяти",
    13: "тринадцять тринадцяти",
    14: "чотирнадцять чотирнадцяти",
    15: "п'ятнадцять п'ятнадцяти",
    16: "шістнадцять шістнадцяти",
    17: "сімнадцять сімнадцяти",
    18: "вісімнадцять вісімнадцяти",
    19: "дев'ятнадцять дев'ятнадцяти",
    20: "двадцять двадцяти",
    30: "тридцять тридцяти",
    40: "сорок сорока",
    50: "п'ятдесят п'ятдесяти",
    60: "шістдесят шістдесяти",
    70: "сімдесят сімдесяти",
    80: "вісімдесят вісімдесяти",
    90: "дев'яносто дев'яноста",
    100: "сто ста",
    200: "двісті двохсот",
    300: "триста трьохсот",
    400: "чотириста чотирьохсот",
    500: "п'ятсот п'ятисот",
    600: "шістсот шестисот",
    700: "сімсот семисот",
    800: "вісімсот восьмисот",
    900: "дев'ятсот дев'ятисот",
    1000: "тисяча тисячі тисяч тисячу тисячею тисячам",
}
_UK_STEMS = {
    1: "перш", 2: "друг", 3: "трет*", 4: "четверт", 5: "п'ят", 6: "шост", 7: "сьом", 8: "восьм",
    9: "дев'ят", 10: "десят", 11: "одинадцят", 12: "дванадцят", 13: "тринадцят", 14: "чотирнадцят",
    15: "п'ятнадцят", 16: "шістнадцят", 17: "сімнадцят", 18: "вісімнадцят", 19: "дев'ятнадцят",
    20: "двадцят", 30: "тридцят", 40: "сороков", 50: "п'ятдесят", 60: "шістдесят", 70: "сімдесят",
    80: "вісімдесят", 90: "дев'яност",
    100: "сот", 200: "двохсот", 300: "трьохсот", 400: "чотирьохсот", 500: "п'ятисот", 600: "шестисот",
    700: "семисот", 800: "восьмисот", 900: "дев'ятисот", 1000: "тисячн", 2000: "двотисячн",
}

# --- Russian --------------------------------------------------------------------------------------
_RU_CARD = {
    0: "ноль нуль ноля нолю",
    1: "один одна одно одного одной одному одну одним одном одни",
    2: "два две двух двум двумя",
    3: "три трех трем тремя",
    4: "четыре четырех четырем четырьмя",
    5: "пять пяти пятью",
    6: "шесть шести шестью",
    7: "семь семи семью",
    8: "восемь восьми восемью",
    9: "девять девяти девятью",
    10: "десять десяти",
    11: "одиннадцать одиннадцати",
    12: "двенадцать двенадцати",
    13: "тринадцать тринадцати",
    14: "четырнадцать четырнадцати",
    15: "пятнадцать пятнадцати",
    16: "шестнадцать шестнадцати",
    17: "семнадцать семнадцати",
    18: "восемнадцать восемнадцати",
    19: "девятнадцать девятнадцати",
    20: "двадцать двадцати",
    30: "тридцать тридцати",
    40: "сорок сорока",
    50: "пятьдесят пятидесяти",
    60: "шестьдесят шестидесяти",
    70: "семьдесят семидесяти",
    80: "восемьдесят восьмидесяти",
    90: "девяносто девяноста",
    100: "сто ста",
    200: "двести двухсот",
    300: "триста трехсот",
    400: "четыреста четырехсот",
    500: "пятьсот пятисот",
    600: "шестьсот шестисот",
    700: "семьсот семисот",
    800: "восемьсот восьмисот",
    900: "девятьсот девятисот",
    1000: "тысяча тысячи тысяч тысячу тысячей тысячам",
}
_RU_STEMS = {
    1: "перв", 2: "втор", 3: "трет*", 4: "четверт", 5: "пят", 6: "шест", 7: "седьм", 8: "восьм",
    9: "девят", 10: "десят", 11: "одиннадцат", 12: "двенадцат", 13: "тринадцат", 14: "четырнадцат",
    15: "пятнадцат", 16: "шестнадцат", 17: "семнадцат", 18: "восемнадцат", 19: "девятнадцат",
    20: "двадцат", 30: "тридцат", 40: "сороков", 50: "пятидесят", 60: "шестидесят", 70: "семидесят",
    80: "восьмидесят", 90: "девяност",
    100: "сот", 200: "двухсот", 300: "трехсот", 400: "четырехсот", 500: "пятисот", 600: "шестисот",
    700: "семисот", 800: "восьмисот", 900: "девятисот", 1000: "тысячн", 2000: "двухтысячн",
}

# --- English --------------------------------------------------------------------------------------
_EN_UNITS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
            "sixteen seventeen eighteen nineteen".split()
_EN_UNITS_ORD = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth " \
                "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth".split()
_EN_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_EN_TENS_ORD = "twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth".split()


def _en_table() -> Table:
    table: Table = {}
    for value, (card, ordinal) in enumerate(zip(_EN_UNITS, _EN_UNITS_ORD, strict=True), start=1):
        table[card] = table[ordinal] = (value, _cat(value))
    for value, (card, ordinal) in enumerate(zip(_EN_TENS, _EN_TENS_ORD, strict=True), start=2):
        table[card] = table[ordinal] = (value * 10, "D")
    for word in ("zero", "nought", "naught"):
        table[word] = (0, "Z")
    table["fourty"] = (40, "D")
    table["hundred"] = table["hundredth"] = (100, "M")
    table["thousand"] = table["thousandth"] = (1000, "K")
    return table


_HARD_PL = "y ego ej a e ym emu ych ymi ą"
_SOFT_PL = "i iego iej a ie im iemu ich imi ą"
_TABLES: dict[str, Table] = {
    "pl": _make_table(_PL_CARD, _PL_STEMS, _HARD_PL, _SOFT_PL),
    "uk": _make_table(
        _UK_CARD, _UK_STEMS,
        "ий ого ому им ім ій а ої у ою е і их ими",
        "ій ього ьому ім я ьої ю ьою є і іх іми",
    ),
    "ru": _make_table(
        _RU_CARD, _RU_STEMS,
        "ый ой ого ому ым ом ая ую ое ые ых ыми ою",
        "ий ьего ьему ьим ьем ья ьей ью ье ьи ьих ьими",
    ),
    "en": _en_table(),
}

# Ordinal suffixes glued to digits: "14th", "14-го", "14-ego".
_DIGIT_SUFFIX = {
    "en": re.compile(r"(?<=\d)(?:st|nd|rd|th)(?![^\W\d_])"),
    "pl": re.compile(r"(?<=\d)-(?:ego|ej|emu|ym|ych|go|y|a|e|i)(?![^\W\d_])"),
    "uk": re.compile(r"(?<=\d)-(?:ого|ому|ої|ій|ий|им|их|го|му|й|а|е|я|є|і)(?![^\W\d_])"),
    "ru": re.compile(r"(?<=\d)-(?:ого|ому|ой|ый|ым|ом|ых|ая|ое|го|му|й|я|е|ю)(?![^\W\d_])"),
}
_TOKEN = re.compile(r"[^\W_]+")
_ALL_DIGITS = re.compile(r"\d+")


def _read_number(tokens: list[str], i: int, table: Table, lang: str) -> tuple[int, int]:
    """Read one number starting at ``tokens[i]``; return (value, index of the first unread token)."""
    last: str | None = None
    thousands = cur = 0
    has_k = False
    j = i
    while j < len(tokens):
        tok = tokens[j]
        if lang == "en" and tok == "and" and last is not None and j + 1 < len(tokens):
            nxt = table.get(tokens[j + 1])
            if nxt and last in _FOLLOWS[nxt[1]] and not (nxt[1] == "K" and has_k):
                j += 1
                continue
        entry = table.get(tok)
        if entry is None:
            break
        value, cat = entry
        if last not in _FOLLOWS[cat] or (cat == "K" and has_k):
            break
        if cat == "K":
            thousands, cur, has_k = (cur or 1) * 1000, 0, True
        elif cat == "F":
            thousands, has_k, cat = value, True, "K"
        elif cat == "M":
            cur = (cur or 1) * 100
            cat = "H"
        else:
            cur += value
        last = cat
        j += 1
        if cat == "Z":
            break
    return thousands + cur, j


def normalize(text: str, lang: str) -> str:
    """Lowercase ``text``, drop punctuation and turn spelled-out numbers into digits (see module docs)."""
    if lang not in _TABLES:
        raise ValueError(f"unsupported language {lang!r}; expected one of {LANGS}")
    table = _TABLES[lang]
    folded = _DIGIT_SUFFIX[lang].sub("", _fold(text))
    tokens = _TOKEN.findall(folded)

    def is_number(tok: str) -> bool:
        return tok in table or bool(_ALL_DIGITS.fullmatch(tok))

    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in table:
            value, i = _read_number(tokens, i, table, lang)
            out.append(str(value))
            continue
        if lang == "en" and tok == "oh" and 0 < i < len(tokens) - 1 and is_number(tokens[i - 1]) \
                and is_number(tokens[i + 1]):
            out.append("0")
        else:
            out.append(tok)
        i += 1
    return " ".join(out)


def numbers(text: str, lang: str) -> list[str]:
    """Digit tokens of ``normalize(text, lang)``, in order."""
    return [tok for tok in normalize(text, lang).split() if _ALL_DIGITS.fullmatch(tok)]
