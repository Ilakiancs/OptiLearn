"""Standard Sinhala and Tamil school terms reach the prompts and are checked in outputs."""

import json

import pytest

from app.core import glossary
from app.core.languages import language_output_issue

_REAL_ENTRIES = glossary._entries

FIXTURE = [
    {"en": "photosynthesis", "si": "ප්‍රභාසංශ්ලේෂණය", "ta": "ஒளித்தொகுப்பு"},
    {"en": "carbon dioxide", "si": "කාබන් ඩයොක්සයිඩ්", "ta": "காபனீரொட்சைட்டு"},
    {"en": "carbon", "si": "කාබන්", "ta": "காபன்"},
    {"en": "cell", "si": "සෛලය", "ta": "கலம்"},
    {"en": "energy", "si": "ශක්තිය", "ta": ""},
]


def test_unreviewed_related_glossary_terms_are_not_used(tmp_path, monkeypatch):
    terms = [
        {"en": "angle", "si": "කෝණය", "ta": "கோணம்", "related_glossary": False, "reviewed": False},
        {"en": "division", "si": "බෙදීම", "ta": "பிரிவு", "related_glossary": True, "reviewed": False},
        {"en": "perimeter", "si": "පරිමිතිය", "ta": "சுற்றளவு", "related_glossary": True, "reviewed": False},
    ]
    (tmp_path / "school_terms.json").write_text(json.dumps({"terms": terms}), encoding="utf-8")
    reviewed = [{"en": "perimeter", "reviewed": True}]
    (tmp_path / "school_terms_reviewed.json").write_text(json.dumps({"terms": reviewed}), encoding="utf-8")
    monkeypatch.setattr(glossary, "_DIR", tmp_path)
    entries = _REAL_ENTRIES.__wrapped__()
    assert sorted(e["en"] for e in entries) == ["angle", "perimeter"]


@pytest.fixture(autouse=True)
def fixture_glossary(monkeypatch):
    entries = sorted(FIXTURE, key=lambda e: -len(e["en"]))
    monkeypatch.setattr(glossary, "_entries", lambda: entries)


def test_terms_found_in_english_source():
    text = "Photosynthesis uses carbon dioxide and gives plant cells energy."
    assert glossary.terms_for(text, "si") == [
        ("photosynthesis", "ප්‍රභාසංශ්ලේෂණය"),
        ("carbon dioxide", "කාබන් ඩයොක්සයිඩ්"),
        ("energy", "ශක්තිය"),
        ("cell", "සෛලය"),
    ]


def test_longer_term_wins_over_the_word_inside_it():
    terms = dict(glossary.terms_for("Plants take in carbon dioxide.", "ta"))
    assert "carbon dioxide" in terms and "carbon" not in terms


def test_no_terms_for_languages_without_a_glossary():
    assert glossary.terms_for("Photosynthesis", "fr") == []
    assert glossary.glossary_lines("Photosynthesis", "ar") == ""


def test_missing_target_term_is_skipped():
    assert glossary.terms_for("Energy", "ta") == []


def test_sinhala_source_gives_tamil_terms():
    assert glossary.terms_for("ප්‍රභාසංශ්ලේෂණයේදී ශාක ආහාර සාදයි", "ta") == [
        ("ප්‍රභාසංශ්ලේෂණය", "ஒளித்தொகுப்பு"),
    ]


def test_missing_terms_detects_a_wrong_word():
    source = "Photosynthesis happens in the leaf."
    wrong = "ප්‍රාණෝදය කොළයේ සිදු වේ."
    right = "ප්‍රභාසංශ්ලේෂණයේදී කොළයේ සිදු වේ."  # inflected form still counts
    assert glossary.missing_terms(source, wrong, "si") == [("photosynthesis", "ප්‍රභාසංශ්ලේෂණය")]
    assert glossary.missing_terms(source, right, "si") == []


def test_tamil_m_ending_noun_inflects():
    assert glossary.missing_terms("A cell divides.", "கலத்தின் பிரிவு", "ta") == []


def test_retry_note_names_the_terms():
    note = glossary.missing_terms_note([("photosynthesis", "ප්‍රභාසංශ්ලේෂණය")])
    assert "photosynthesis = ප්‍රභාසංශ්ලේෂණය" in note


def test_other_indic_scripts_in_sinhala_are_rejected():
    gujarati_slip = "ශ්වසනය પ્રકાશસંશ્લેષણ වලට විරුද්ධයි"
    malayalam_slip = "ප්‍රශ්න තුන മുതൽ පහ දක්වා"
    assert "unrelated script" in language_output_issue(gujarati_slip, "si")
    assert "unrelated script" in language_output_issue(malayalam_slip, "si")
    assert language_output_issue("ප්‍රභාසංශ්ලේෂණය යනු ශාක ආහාර සාදන ආකාරයයි.", "si") == ""


def test_other_indic_scripts_in_tamil_are_rejected():
    assert "unrelated script" in language_output_issue("ஒளித்தொகுப்பு प्रकाश", "ta")
    assert language_output_issue("தாவரங்கள் ஒளித்தொகுப்பு செய்கின்றன.", "ta") == ""


def test_shipped_glossary_is_well_formed():
    """The generated file: every term is in the right script and photosynthesis is there."""
    import json
    import re

    data = json.loads((glossary._DIR / "school_terms.json").read_text(encoding="utf-8"))
    terms = {t["en"]: t for t in data["terms"]}
    assert len(terms) > 200
    assert terms["photosynthesis"]["si"] == "ප්‍රභාසංශ්ලේෂණය"
    assert terms["photosynthesis"]["ta"] == "ஒளித்தொகுப்பு"
    for entry in data["terms"]:
        if entry["si"]:
            assert re.search(r"[඀-෿]", entry["si"]), entry
            assert not re.search(r"[ऀ-ൿ]", entry["si"]), entry
        if entry["ta"]:
            assert re.search(r"[஀-௿]", entry["ta"]), entry
            assert not re.search(r"[඀-෿ऀ-୿]", entry["ta"]), entry


def test_english_question_about_a_sinhala_word_uses_the_sinhala_glossary():
    text = "What is the Sinhala word for photosynthesis?"
    assert glossary.glossary_language("en", text) == "si"
    block = glossary.glossary_prompt_block(text, glossary.glossary_language("en", text))
    assert "ප්‍රභාසංශ්ලේෂණය" in block


def test_sinhala_classroom_keeps_the_official_term_for_an_english_question():
    block = glossary.glossary_prompt_block(
        "explain photosynthesis",
        glossary.glossary_language("si", "explain photosynthesis"),
    )
    assert "ප්‍රභාසංශ්ලේෂණය" in block


def test_translate_and_learn_prompts_do_not_ask_for_a_greeting():
    from app.api.routes.feature1 import _ASK_PROMPT, _EXPLAIN_PROMPT

    for prompt in (_ASK_PROMPT, _EXPLAIN_PROMPT):
        assert "Do not greet" in prompt
        assert "do not start by saying their name" in prompt
