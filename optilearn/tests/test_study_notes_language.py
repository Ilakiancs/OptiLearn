"""Study notes keep every fixed label in the student's language (issue #65)."""

import asyncio
import re
from pathlib import Path

import pytest

from app.core.languages import language_output_issue
from app.core.study_notes import (
    SUMMARY_HEADINGS,
    fallback_notes,
    finalize_notes,
    has_summary_section,
    localize_summary_heading,
    notes_for_display,
    notes_need_more_coverage,
    summary_heading,
    summary_section_instruction,
)

SINHALA_TRANSCRIPT = (
    "ශාක සූර්යාලෝකය, ජලය සහ කාබන් ඩයොක්සයිඩ් භාවිත කර ආහාර නිපදවයි. "
    "මෙම ක්‍රියාවලිය කොළ තුළ සිදු වේ. "
    "ක්ලෝරෆිල් ආලෝකය අවශෝෂණය කරයි. "
    "ඔක්සිජන් අතුරු ඵලයක් ලෙස නිකුත් වේ."
)
TAMIL_TRANSCRIPT = (
    "தாவரங்கள் சூரிய ஒளி, நீர் மற்றும் காபனீரொட்சைட்டைப் பயன்படுத்தி உணவைத் தயாரிக்கின்றன. "
    "இந்தச் செயல்முறை இலைகளில் நடைபெறுகிறது. "
    "பச்சையம் ஒளியை உறிஞ்சுகிறது. "
    "ஒட்சிசன் வெளியேற்றப்படுகிறது."
)
APP_DIR = Path(__file__).resolve().parents[1] / "app"


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines()]


@pytest.mark.parametrize("language, transcript", [("si", SINHALA_TRANSCRIPT), ("ta", TAMIL_TRANSCRIPT)])
def test_fallback_notes_have_no_english_labels(language, transcript):
    notes = fallback_notes(transcript, language)
    assert f"## {SUMMARY_HEADINGS[language]}" in _lines(notes)
    assert not re.search(r"[A-Za-z]", notes), notes
    assert language_output_issue(notes, language) == ""


@pytest.mark.parametrize("language", ["si", "ta"])
def test_fallback_notes_for_empty_transcript_are_localized(language):
    notes = fallback_notes("", language)
    assert not re.search(r"[A-Za-z]", notes), notes


def test_english_fallback_keeps_in_summary():
    notes = fallback_notes("Plants make food from sunlight. Leaves hold chlorophyll.", "en")
    assert "## In summary" in _lines(notes)


@pytest.mark.parametrize(
    "english_line",
    ["In summary:", "In summary", "## In summary:", "**In summary:**", "### Summary", "in summary："],
)
@pytest.mark.parametrize("language", ["si", "ta"])
def test_english_summary_heading_from_model_is_localized(language, english_line):
    notes = f"## ප්‍රභාසංශ්ලේෂණය\n- කරුණ\n\n{english_line}\n- කරුණ"
    fixed = localize_summary_heading(notes, language)
    assert f"## {SUMMARY_HEADINGS[language]}" in _lines(fixed)
    assert "summary" not in fixed.lower()


def test_bullets_and_other_headings_are_not_rewritten():
    notes = "## Photosynthesis summary\n- In summary: plants make food\n\n## In summary\n- point"
    fixed = localize_summary_heading(notes, "en")
    assert fixed == notes


@pytest.mark.parametrize("language", ["si", "ta"])
def test_localized_heading_counts_as_summary(language):
    notes = f"## මාතෘකාව\n- කරුණ\n\n## {SUMMARY_HEADINGS[language]}\n- කරුණ"
    assert has_summary_section(notes, language)
    assert not has_summary_section("## මාතෘකාව\n- කරුණ", language)


def test_correct_localized_notes_are_not_replaced_by_fallback():
    """The old check required English 'In summary:' and threw correct si/ta notes away."""
    body = "\n".join(f"- {SINHALA_TRANSCRIPT}" for _ in range(4))
    model_notes = f"## ප්‍රභාසංශ්ලේෂණය\n{body}\n\n## සාරාංශය\n- ශාක ආහාර නිපදවයි."
    assert not notes_need_more_coverage(model_notes, SINHALA_TRANSCRIPT, "si")
    assert finalize_notes(model_notes, SINHALA_TRANSCRIPT, "si") == model_notes


def test_finalize_localizes_english_heading_and_uses_fallback_when_empty():
    body = "\n".join(f"- {TAMIL_TRANSCRIPT}" for _ in range(4))
    model_notes = f"## ஒளித்தொகுப்பு\n{body}\n\nIn summary:\n- தாவரங்கள் உணவைத் தயாரிக்கின்றன."
    final = finalize_notes(model_notes, TAMIL_TRANSCRIPT, "ta")
    assert "In summary" not in final
    assert "## சுருக்கம்" in _lines(final)

    empty = finalize_notes("", TAMIL_TRANSCRIPT, "ta")
    assert "## சுருக்கம்" in _lines(empty)
    assert not re.search(r"[A-Za-z]", empty)


def test_stored_notes_from_before_the_fix_are_localized_on_read():
    stored = "## ප්‍රභාසංශ්ලේෂණය\n- කරුණ\n\nIn summary:\n- කරුණ"
    assert "## සාරාංශය" in _lines(notes_for_display(stored, "si"))
    # Languages without a known heading are left as they were stored.
    assert notes_for_display(stored, "so") == stored


@pytest.mark.parametrize("language", ["si", "ta"])
def test_prompt_asks_for_heading_in_target_language(language):
    instruction = summary_section_instruction(language)
    assert f'"## {SUMMARY_HEADINGS[language]}"' in instruction
    assert "Do not write this heading in English" in instruction


def test_prompt_for_unlisted_language_never_asks_for_english():
    instruction = summary_section_instruction("so")
    assert "Somali" in instruction
    assert "never English" in instruction
    # The heading cannot be matched for unlisted languages, so it is not required.
    assert has_summary_section("## Cinwaan\n- qodob", "so")


def test_summary_heading_normalizes_codes():
    assert summary_heading("Sinhala") == SUMMARY_HEADINGS["si"]
    assert summary_heading("TA") == SUMMARY_HEADINGS["ta"]
    assert summary_heading(None) == "In summary"


@pytest.mark.parametrize("language", sorted(set(SUMMARY_HEADINGS) & {"si", "ta", "uk", "ps", "ru"}))
def test_summary_headings_use_the_languages_own_script(language):
    assert language_output_issue(SUMMARY_HEADINGS[language], language) == ""


def test_no_route_writes_english_summary_label_into_notes():
    """Guard against the bug coming back: notes labels belong in app/core/study_notes.py."""
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        if path.name == "study_notes.py":
            continue
        text = path.read_text(encoding="utf-8")
        if re.search(r"in summary\s*:", text, flags=re.IGNORECASE):
            offenders.append(str(path.relative_to(APP_DIR)))
    assert offenders == []


def test_live_class_notes_endpoint_localizes_stored_english_heading(api_client):
    import aiosqlite

    from app.core.config import settings

    async def seed() -> None:
        async with aiosqlite.connect(settings.DB_PATH) as conn:
            await conn.execute(
                "INSERT INTO live_class_notes (session_id, target_language, notes_text, status) "
                "VALUES (?, ?, ?, 'ready')",
                ("lc-65", "ta", "## ஒளித்தொகுப்பு\n- குறிப்பு\n\nIn summary:\n- குறிப்பு"),
            )
            await conn.commit()

    asyncio.run(seed())
    r = api_client.get("/api/live-class/lc-65/notes", params={"target_language": "ta"})
    assert r.status_code == 200, r.text
    notes = r.json()["notes_text"]
    assert "In summary" not in notes
    assert "## சுருக்கம்" in _lines(notes)
