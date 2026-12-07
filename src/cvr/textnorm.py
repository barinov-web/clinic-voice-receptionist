"""Name matching across scripts and spellings.

A Ukrainian caller says "Олена Кривоненко"; the clinic record says "Ołena Krywonenko" (Polish
transliteration). Speech recognition may also drop a letter. We compare names after
transliteration to plain Latin, removing diacritics, with a small edit-distance allowance.
"""

from __future__ import annotations

import unicodedata

# Cyrillic -> Polish-style Latin (the spelling Polish clinic records use for Ukrainian names)
_UK = {"а": "a", "б": "b", "в": "w", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "je", "ж": "z", "з": "z",
       "и": "y", "і": "i", "ї": "ji", "й": "j", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
       "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "ch", "ц": "c", "ч": "cz", "ш": "sz", "щ": "szcz",
       "ь": "", "ю": "ju", "я": "ja", "'": "", "’": ""}
_RU_EXTRA = {"г": "g", "и": "i", "ы": "y", "э": "e", "ё": "jo", "ъ": ""}


def translit(s: str) -> str:
    s = s.lower()
    is_ru = any(c in s for c in "ыэёъ")
    table = {**_UK, **(_RU_EXTRA if is_ru else {})}
    return "".join(table.get(c, c) for c in s)


def plain(s: str) -> str:
    """Lowercase Latin letters only: transliterated, no diacritics, ł -> l, spaces collapsed."""
    s = translit(s).replace("ł", "l")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(c if c.isalpha() or c == " " else " " for c in s)
    return " ".join(s.split())


def _fold(s: str) -> str:
    """Spelling-insensitive key: Polish and English spellings of the same sound look alike."""
    for a, b in (("sz", "s"), ("cz", "c"), ("ch", "h"), ("w", "v"), ("y", "i"), ("j", "i"), ("rz", "z")):
        s = s.replace(a, b)
    return s


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def name_close(heard: str, record: str) -> bool:
    """True if a heard name is the same name as in the record, allowing a small spelling slip."""
    a, b = _fold(plain(heard)), _fold(plain(record))
    if not a or not b:
        return False
    if a == b:
        return True
    return edit_distance(a, b) <= max(1, len(b) // 6)


def full_name_matches(heard_full: str, first: str, last: str) -> bool:
    words = plain(heard_full).split()
    if not words:
        return False
    surname_ok = any(name_close(w, last) for w in words)
    first_ok = any(name_close(w, first) for w in words)
    return surname_ok and first_ok
