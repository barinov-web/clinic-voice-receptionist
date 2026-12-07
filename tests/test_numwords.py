"""Tests for cvr.numwords: spelled-out numbers -> digits in pl / uk / ru / en."""

import pytest

from cvr.numwords import normalize, numbers

NORMALIZE_CASES = [
    # Polish cardinals
    ("pl", "dwadzieścia trzy", "23"),
    ("pl", "zero", "0"),
    ("pl", "sto", "100"),
    ("pl", "dwieście osiemdziesiąt złotych", "280 zlotych"),
    ("pl", "trzysta pięćdziesiąt", "350"),
    ("pl", "dwa tysiące dwadzieścia cztery", "2024"),
    ("pl", "tysiąc dziewięćset", "1900"),
    ("pl", "pięć tysięcy sto", "5100"),
    ("pl", "jedna", "1"),
    ("pl", "jednego", "1"),
    # Polish ordinals
    ("pl", "tysiąc dziewięćset siedemdziesiątego pierwszego", "1971"),
    ("pl", "tysiąc dziewięćset osiemdziesiątego siódmego", "1987"),
    ("pl", "dwa tysiące czwarty", "2004"),
    ("pl", "dwutysięczny", "2000"),
    ("pl", "dwudziestego trzeciego", "23"),
    ("pl", "trzydziestej pierwszej", "31"),
    ("pl", "drugiego marca", "2 marca"),
    ("pl", "setny", "100"),
    # Polish phone and time
    ("pl", "dziewięćset dziewięćdziesiąt dziewięć siedemset osiem pięćset", "999 708 500"),
    ("pl", "dziewięć dziewięć dziewięć", "9 9 9"),
    ("pl", "o piętnastej trzydzieści", "o 15 30"),
    ("pl", "na dziesiątą dwadzieścia", "na 10 20"),
    # Polish without diacritics
    ("pl", "dziewiec piec siedemdziesiat", "9 5 70"),
    ("pl", "osiemdziesiat piec", "85"),
    # Ukrainian
    ("uk", "двадцять три", "23"),
    ("uk", "нуль", "0"),
    ("uk", "двісті п'ятдесят", "250"),
    ("uk", "п’ятсот два", "502"),
    ("uk", "тисяча дев'ятсот сімдесят першого року", "1971 року"),
    ("uk", "дев'ятнадцять вісімдесят сім", "19 87"),
    ("uk", "п'ятнадцятої тридцять", "15 30"),
    ("uk", "двадцять третього", "23"),
    ("uk", "дві тисячі четвертого", "2004"),
    # Russian
    ("ru", "двадцать три", "23"),
    ("ru", "ноль", "0"),
    ("ru", "тысяча девятьсот семьдесят первого года", "1971 года"),
    ("ru", "в пятнадцать тридцать", "в 15 30"),
    ("ru", "пятнадцатого", "15"),
    ("ru", "двадцать третьего", "23"),
    ("ru", "две тысячи четвёртого", "2004"),
    ("ru", "девятьсот девяносто девять семьсот восемь пятьсот", "999 708 500"),
    # English
    ("en", "twenty-three", "23"),
    ("en", "two thousand and four", "2004"),
    ("en", "one hundred and five", "105"),
    ("en", "nineteen seventy-one", "19 71"),
    ("en", "the fourteenth of May", "the 14 of may"),
    ("en", "twenty-first", "21"),
    ("en", "thirty first", "31"),
    ("en", "nine nine nine", "9 9 9"),
    ("en", "nine oh five", "9 0 5"),
    ("en", "oh my", "oh my"),
    ("en", "two hundred and eighty zloty", "280 zloty"),
    # digits and punctuation
    ("pl", "999-708-500", "999 708 500"),
    ("pl", "+48 999 100 200", "48 999 100 200"),
    ("pl", "o 9:20", "o 9 20"),
    ("en", "14th of May", "14 of may"),
    ("uk", "14-го травня", "14 травня"),
    ("pl", "Dzień dobry, jestem Anna!", "dzien dobry jestem anna"),
    ("pl", "  wiele   spacji ", "wiele spacji"),
    ("pl", "", ""),
    # mixed digits and words
    ("pl", "numer 600 sto dwadzieścia", "numer 600 120"),
    ("ru", "Алла Ёлкина, 12 мая", "алла елкина 12 мая"),
]


@pytest.mark.parametrize(("lang", "text", "expected"), NORMALIZE_CASES)
def test_normalize(lang, text, expected):
    assert normalize(text, lang) == expected


NUMBERS_CASES = [
    ("pl", "czternastego maja tysiąc dziewięćset siedemdziesiątego pierwszego roku", ["14", "1971"]),
    ("uk", "чотирнадцятого травня тисяча дев'ятсот сімдесят першого року", ["14", "1971"]),
    ("ru", "четырнадцатого мая тысяча девятьсот семьдесят первого года", ["14", "1971"]),
    ("en", "the fourteenth of May, nineteen seventy-one", ["14", "19", "71"]),
    ("pl", "pięćset dwa, nie, przepraszam, pięćset", ["502", "500"]),
    ("uk", "п'ятсот два, ні, вибачте, п'ятсот", ["502", "500"]),
    ("ru", "пятьсот два, нет, извините, пятьсот", ["502", "500"]),
    ("en", "five oh two, no, sorry, five hundred", ["5", "0", "2", "500"]),
    ("pl", "dwieście osiemdziesiąt złotych", ["280"]),
    ("uk", "двісті вісімдесят гривень", ["280"]),
    ("ru", "двести восемьдесят рублей", ["280"]),
    ("pl", "wizyta jest o dziewiątej dwadzieścia", ["9", "20"]),
    ("pl", "wizyta o 9:20", ["9", "20"]),
    ("en", "my number is 999-708-500", ["999", "708", "500"]),
    ("pl", "dzień dobry, chciałbym umówić wizytę", []),
    ("en", "hello, I would like to book an appointment", []),
    ("pl", "wizyta za sto dni", ["100"]),
]


@pytest.mark.parametrize(("lang", "text", "expected"), NUMBERS_CASES)
def test_numbers(lang, text, expected):
    assert numbers(text, lang) == expected


def test_spoken_and_written_forms_agree():
    pairs = [
        ("pl", "dwudziestego trzeciego maja", "23 maja"),
        ("ru", "двадцать третьего мая", "23 мая"),
        ("uk", "двадцять третього травня", "23 травня"),
        ("en", "the twenty-third of May", "the 23 of May"),
    ]
    for lang, spoken, written in pairs:
        assert normalize(spoken, lang) == normalize(written, lang)


def test_cyrillic_stays_cyrillic_and_latin_loses_diacritics():
    assert normalize("Їжак й Щука", "uk") == "їжак й щука"
    assert normalize("Łódź, żółć", "pl") == "lodz zolc"


def test_unknown_language_raises():
    with pytest.raises(ValueError):
        normalize("jeden", "de")
