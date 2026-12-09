"""Numbers are read aloud as Sinhala or Tamil words instead of being dropped."""

import pytest

from app.services.number_words import sinhala_number, spell_numbers, tamil_number


@pytest.mark.parametrize(
    "n, words",
    [
        (0, "බිංදුව"),
        (4, "හතර"),
        (12, "දොළහ"),
        (20, "විස්ස"),
        (25, "විසිපහ"),
        (99, "අනූනවය"),
        (100, "සියය"),
        (120, "එකසිය විස්ස"),
        (500, "පන්සියය"),
        (1000, "දහස"),
        (1500, "එක්දහස් පන්සියය"),
        (2025, "දෙදහස් විසිපහ"),
        (25000, "විසිපහ දහස"),
    ],
)
def test_sinhala_numbers(n, words):
    assert sinhala_number(n) == words


@pytest.mark.parametrize(
    "n, words",
    [
        (0, "பூஜ்ஜியம்"),
        (8, "எட்டு"),
        (15, "பதினைந்து"),
        (21, "இருபத்து ஒன்று"),
        (100, "நூறு"),
        (250, "இருநூற்று ஐம்பது"),
        (900, "தொள்ளாயிரம்"),
        (1000, "ஆயிரம்"),
        (2025, "இரண்டாயிரத்து இருபத்து ஐந்து"),
    ],
)
def test_tamil_numbers(n, words):
    assert tamil_number(n) == words


def test_spell_numbers_in_sentences():
    assert spell_numbers("x = 3.5", "si") == "x = තුන දශම පහ"
    assert spell_numbers("1/4 + 1/2", "si") == "හතරෙන් එක + දෙකෙන් එක"
    assert spell_numbers("3/4", "ta") == "நான்கில் மூன்று"
    assert spell_numbers("1,500 பேர்", "ta") == "ஆயிரத்து ஐந்நூறு பேர்"
    assert spell_numbers("-8", "ta") == "கழித்தல் எட்டு"


def test_other_text_is_untouched():
    assert spell_numbers("Grade 6 science", "en") == "Grade 6 science"
    assert spell_numbers("H2O and CO2", "si") == "H2O and CO2"  # formulae keep their digits
    assert spell_numbers("12/05/2025", "si") != "දොළහෙන් පහ/2025"
    assert spell_numbers("ශ්‍රේණිය", "si") == "ශ්‍රේණිය"
