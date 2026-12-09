"""Spell numbers as Sinhala or Tamil words before read-aloud.

The Sinhala voice has no digit symbols and the Tamil voice lacks some, so "8" or
"2025" would be skipped or mangled. Whole numbers up to 9,999 use the usual spoken
forms; bigger numbers are read in parts, decimals digit by digit after the point.
These forms should be checked by a Sinhala and a Tamil teacher, like the glossary.
"""
from __future__ import annotations

import re

# Sinhala ---------------------------------------------------------------------
_SI_UNITS = ["බිංදුව", "එක", "දෙක", "තුන", "හතර", "පහ", "හය", "හත", "අට", "නවය"]
_SI_TEENS = ["දහය", "එකොළහ", "දොළහ", "දහතුන", "දාහතර", "පහළොව", "දාසය", "දාහත", "දහඅට", "දහනවය"]
_SI_TENS = {2: "විස්ස", 3: "තිහ", 4: "හතළිහ", 5: "පනහ", 6: "හැට", 7: "හැත්තෑව", 8: "අසූව", 9: "අනූව"}
_SI_TENS_JOIN = {2: "විසි", 3: "තිස්", 4: "හතළිස්", 5: "පනස්", 6: "හැට", 7: "හැත්තෑ", 8: "අසූ", 9: "අනූ"}
# Leading form of 1-9 before සිය (hundred) and දහස (thousand).
_SI_PREFIX = ["", "එක", "දෙ", "තුන්", "හාර", "පන්", "හය", "හත්", "අට", "නව"]
_SI_THOUSAND_PREFIX = ["", "එක්", "දෙ", "තුන්", "හාර", "පන්", "හය", "හත්", "අට", "නව"]


def _si_below_100(n: int) -> str:
    if n < 10:
        return _SI_UNITS[n]
    if n < 20:
        return _SI_TEENS[n - 10]
    tens, unit = divmod(n, 10)
    return _SI_TENS[tens] if unit == 0 else _SI_TENS_JOIN[tens] + _SI_UNITS[unit]


def _si_below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if not hundreds:
        return _si_below_100(rest)
    if rest == 0:
        return "සියය" if hundreds == 1 else _SI_PREFIX[hundreds] + "සියය"
    return f"{_SI_PREFIX[hundreds]}සිය {_si_below_100(rest)}"


def sinhala_number(n: int) -> str:
    if n < 0:
        return "සෘණ " + sinhala_number(-n)
    if n < 1000:
        return _si_below_1000(n)
    if n < 10000:
        thousands, rest = divmod(n, 1000)
        if rest == 0:
            return "දහස" if thousands == 1 else _SI_THOUSAND_PREFIX[thousands] + "දහස"
        return f"{_SI_THOUSAND_PREFIX[thousands]}දහස් {_si_below_1000(rest)}"
    thousands, rest = divmod(n, 1000)
    if thousands >= 1000:
        return _digits(n, _SI_UNITS)
    head = sinhala_number(thousands)
    return f"{head} දහස" if rest == 0 else f"{head} දහස් {_si_below_1000(rest)}"


# Tamil -----------------------------------------------------------------------
_TA_UNITS = ["பூஜ்ஜியம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது"]
_TA_TEENS = ["பத்து", "பதினொன்று", "பன்னிரண்டு", "பதின்மூன்று", "பதினான்கு", "பதினைந்து",
             "பதினாறு", "பதினேழு", "பதினெட்டு", "பத்தொன்பது"]
_TA_TENS = {2: "இருபது", 3: "முப்பது", 4: "நாற்பது", 5: "ஐம்பது", 6: "அறுபது", 7: "எழுபது", 8: "எண்பது", 9: "தொண்ணூறு"}
_TA_TENS_JOIN = {2: "இருபத்து", 3: "முப்பத்து", 4: "நாற்பத்து", 5: "ஐம்பத்து", 6: "அறுபத்து",
                 7: "எழுபத்து", 8: "எண்பத்து", 9: "தொண்ணூற்று"}
_TA_HUNDREDS = ["", "நூறு", "இருநூறு", "முந்நூறு", "நானூறு", "ஐந்நூறு", "அறுநூறு", "எழுநூறு", "எண்ணூறு", "தொள்ளாயிரம்"]
_TA_HUNDREDS_JOIN = ["", "நூற்று", "இருநூற்று", "முந்நூற்று", "நானூற்று", "ஐந்நூற்று", "அறுநூற்று",
                     "எழுநூற்று", "எண்ணூற்று", "தொள்ளாயிரத்து"]
_TA_THOUSANDS = ["", "ஆயிரம்", "இரண்டாயிரம்", "மூவாயிரம்", "நான்காயிரம்", "ஐயாயிரம்", "ஆறாயிரம்",
                 "ஏழாயிரம்", "எட்டாயிரம்", "ஒன்பதாயிரம்"]


def _ta_below_100(n: int) -> str:
    if n < 10:
        return _TA_UNITS[n]
    if n < 20:
        return _TA_TEENS[n - 10]
    tens, unit = divmod(n, 10)
    return _TA_TENS[tens] if unit == 0 else f"{_TA_TENS_JOIN[tens]} {_TA_UNITS[unit]}"


def _ta_below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if not hundreds:
        return _ta_below_100(rest)
    if rest == 0:
        return _TA_HUNDREDS[hundreds]
    return f"{_TA_HUNDREDS_JOIN[hundreds]} {_ta_below_100(rest)}"


def tamil_number(n: int) -> str:
    if n < 0:
        return "கழித்தல் " + tamil_number(-n)
    if n < 1000:
        return _ta_below_1000(n)
    thousands, rest = divmod(n, 1000)
    if thousands >= 1000:
        return _digits(n, _TA_UNITS)
    head = _TA_THOUSANDS[thousands] if thousands < 10 else f"{tamil_number(thousands)} ஆயிரம்"
    if rest == 0:
        return head
    return f"{head[:-2]}த்து {_ta_below_1000(rest)}"  # ஆயிரம் -> ஆயிரத்து before more


# Shared ----------------------------------------------------------------------
def _digits(n: int, units: list[str]) -> str:
    return " ".join(units[int(d)] for d in str(abs(n)))


def _sinhala_fraction(numerator: int, denominator: int) -> str:
    # "1/4" is said "හතරෙන් එක" (one out of four): the denominator takes -ෙන්.
    return f"{sinhala_number(denominator)}ෙන් {sinhala_number(numerator)}"


def _tamil_fraction(numerator: int, denominator: int) -> str:
    # "1/4" is said "நான்கில் ஒன்று" (one in four): the denominator takes -இல்.
    word = tamil_number(denominator)
    if word.endswith("ு"):
        word = word[:-1] + "ில்"
    elif word.endswith("ம்"):
        word = word[:-2] + "த்தில்"
    else:
        word += "இல்"
    return f"{word} {tamil_number(numerator)}"


_SPELLERS = {
    "si": (sinhala_number, _SI_UNITS, "දශම", _sinhala_fraction),
    "ta": (tamil_number, _TA_UNITS, "புள்ளி", _tamil_fraction),
}
# A simple fraction such as 3/4, but not part of a date like 12/05/2025.
_FRACTION = re.compile(r"(?<![\w/])(\d{1,3})\s*/\s*(\d{1,3})(?![\w/])")
_NUMBER = re.compile(r"(?<![\w.])(-?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![\w])")


def spell_numbers(text: str, language: str) -> str:
    """Replace digits in text with Sinhala or Tamil number words; other languages unchanged."""
    code = (language or "").lower().split("-")[0]
    speller = _SPELLERS.get(code)
    if not speller or not any(ch.isdigit() for ch in text):
        return text
    spell, units, point, fraction = speller
    text = _FRACTION.sub(
        lambda m: fraction(int(m.group(1)), int(m.group(2))) if int(m.group(2)) else m.group(0), text
    )

    def replace(match: re.Match) -> str:
        sign, whole, decimals = match.groups()
        words = spell(int(whole.replace(",", "")) * (-1 if sign else 1))
        if decimals:
            words += f" {point} " + " ".join(units[int(d)] for d in decimals)
        return words

    return _NUMBER.sub(replace, text)
