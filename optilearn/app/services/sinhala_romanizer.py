# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0.
# If a copy of the MPL was not distributed with this file, You can obtain one at
# https://mozilla.org/MPL/2.0/.
#
# Derived from romanizer.py in the SinhalaVITS-TTS voices published by Dialog Axiata PLC
# and the Dialog - University of Moratuwa Research Lab (huggingface.co/dialoglk).
# The mapping tables are unchanged so text is spelled exactly as the voices were trained;
# only the replacement loop was rewritten to use plain string replacement.
"""Sinhala script to the romanized spelling the Dialog/UoM Sinhala voices read."""
from __future__ import annotations

_SPECIALS = [
    ("ඓ", "ai"), ("ඖ", "au"), ("ඍ", "ṛ"), ("ඎ", "ṝ"), ("ඐ", "ḹ"),
    ("අ", "a"), ("ආ", "ā"), ("ඇ", "æ"), ("ඇ", "Æ"), ("ඈ", "ǣ"),
    ("ඉ", "i"), ("ඊ", "ī"), ("උ", "u"), ("ඌ", "ū"), ("එ", "e"), ("ඒ", "ē"),
    ("ඔ", "o"), ("ඕ", "ō"), ("ඞ්", "ṅ"), ("ං", "ṁ"), ("ං", "ṃ"), ("ඃ", "ḥ"), ("ඃ", "Ḥ"),
]

_CONSONANTS = [
    ("ඛ", "kh"), ("ඨ", "ṭh"), ("ඝ", "gh"), ("ඡ", "ch"), ("ඣ", "jh"), ("ඦ", "ñj"),
    ("ඪ", "ḍh"), ("ඬ", "ṇḍ"), ("ථ", "th"), ("ධ", "dh"), ("ඵ", "ph"), ("භ", "bh"),
    ("ඹ", "mb"), ("ඳ", "ṉd"), ("ඟ", "ṉg"), ("ඥ", "gn"), ("ක", "k"), ("ග", "g"),
    ("ච", "c"), ("ජ", "j"), ("ඤ", "ñ"), ("ට", "ṭ"), ("ඩ", "ḍ"), ("ණ", "ṇ"),
    ("ත", "t"), ("ද", "d"), ("න", "n"), ("ප", "p"), ("බ", "b"), ("ම", "m"),
    ("ය", "y"), ("ර", "r"), ("ල", "l"), ("ව", "v"), ("ශ", "ś"), ("ෂ", "ş"),
    ("ෂ", "ṣ"), ("ස", "s"), ("හ", "h"), ("ළ", "ḷ"), ("ෆ", "f"),
]

# (roman prefix, roman vowel, Sinhala vowel sign)
_COMBINATIONS = [
    ("", "", "්"), ("", "a", ""), ("", "ā", "ා"), ("", "æ", "ැ"), ("", "ǣ", "ෑ"),
    ("", "i", "ි"), ("", "ī", "ී"), ("", "u", "ු"), ("", "ū", "ූ"), ("", "e", "ෙ"),
    ("", "ē", "ේ"), ("", "ai", "ෛ"), ("", "o", "ො"), ("", "ō", "ෝ"), ("", "ṛ", "ෘ"),
    ("", "ṝ", "ෲ"), ("", "au", "ෞ"), ("", "ḹ", "ෳ"),
]


def _longest_first(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    # Stable sort, as in the original, so equal-length entries keep their order.
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


_CONSONANT_VOWELS = _longest_first([
    (consonant + sign, prefix + roman + vowel)
    for prefix, vowel, sign in _COMBINATIONS
    for consonant, roman in _CONSONANTS
])
_SPECIALS_SORTED = _longest_first(_SPECIALS)


def sinhala_to_roman(text: str) -> str:
    text = text.replace("‍", "")  # zero-width joiner
    for sinhala, roman in _CONSONANT_VOWELS:
        text = text.replace(sinhala, roman)
    for sinhala, roman in _SPECIALS_SORTED:
        text = text.replace(sinhala, roman)
    return text
