"""PDFs keep both the Sinhala/Tamil text and the English words in it (issue #56)."""

import fitz
import pytest

from app.core.pdf_fonts import (
    FONTS_DIR,
    SCRIPT_FONT_FILES,
    load_pdf_fonts,
    mixed_markup,
    shaping_available,
)

TAMIL_NOTES = (
    "# நீர் சுழற்சி (Water Cycle)\n"
    "சூரிய ஒளி நீரை ஆவியாக்குகிறது. இது evaporation என்று அழைக்கப்படுகிறது.\n"
    "- மேகங்கள் உருவாகின்றன (condensation)\n"
    "- DNAவின் பங்கு\n"
    "## சுருக்கம்\n"
    "In summary: நீர் மீண்டும் கடலுக்கு செல்கிறது."
)
SINHALA_NOTES = (
    "# ජල චක්‍රය (Water Cycle)\n"
    "සූර්ය එළිය ජලය වාෂ්ප කරයි. මෙය evaporation ලෙස හැඳින්වේ.\n"
    "- වලාකුළු සෑදේ (condensation)\n"
    "## සාරාංශය\n"
    "In summary: ජලය නැවත මුහුදට යයි."
)


def _fonts_in(markup: str) -> list[str]:
    import re

    return re.findall(r'<font name="([^"]+)">', markup)


def test_every_script_font_file_is_bundled():
    assert (FONTS_DIR / "NotoSans-Regular.ttf").exists()
    assert (FONTS_DIR / "NotoSans-Bold.ttf").exists()
    for regular, bold in SCRIPT_FONT_FILES.values():
        assert (FONTS_DIR / regular).exists(), regular
        if bold:
            assert (FONTS_DIR / bold).exists(), bold


def test_tamil_heading_uses_tamil_and_latin_fonts():
    fonts = load_pdf_fonts("ta")
    markup = mixed_markup("நீர் சுழற்சி (Water Cycle)", fonts, bold=True)
    assert _fonts_in(markup) == ["NotoSansTamil-Bold", "NotoSans-Bold"]
    assert "Water Cycle" in markup


def test_english_labels_in_a_tamil_pdf_use_the_latin_font():
    fonts = load_pdf_fonts("ta")
    assert _fonts_in(mixed_markup("Student: Kid | Grade 5", fonts)) == ["NotoSans"]


def test_markup_is_escaped():
    fonts = load_pdf_fonts("ta")
    markup = mixed_markup("Kid & <Co>", fonts)
    assert "&amp;" in markup and "&lt;Co&gt;" in markup
    assert "<Co>" not in markup


def test_english_pdf_has_no_script_font():
    fonts = load_pdf_fonts("en")
    assert fonts.script is None
    assert fonts.regular == "NotoSans"


@pytest.mark.skipif(not shaping_available(), reason="uharfbuzz is not installed")
def test_sinhala_vowel_signs_keep_their_width():
    """Noto Sans Sinhala 2.002 gave spacing vowel signs zero width, so letters overlapped."""
    import uharfbuzz as hb

    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(FONTS_DIR / "NotoSansSinhala-Regular.ttf"))))
    buf = hb.Buffer()
    buf.add_str("ලංකාව")  # ං and ා are spacing signs: they must not be zero width
    buf.guess_segment_properties()
    hb.shape(font, buf)
    assert all(pos.x_advance > 0 for pos in buf.glyph_positions)


def _render_notes(language: str, text: str) -> fitz.Document:
    from app.api.routes.translate import _render_notes_pdf

    response = _render_notes_pdf(
        title="Live Class Notes",
        content_text=text,
        content_type="notes",
        target_language=language,
        student={"name": "Kid & <Co>", "grade_level": "5"},
    )
    return fitz.open(stream=response.body, filetype="pdf")


@pytest.mark.parametrize(
    ("language", "text", "script_font"),
    [("ta", TAMIL_NOTES, "NotoSansTamil"), ("si", SINHALA_NOTES, "NotoSansSinhala")],
)
def test_notes_pdf_keeps_english_words_and_labels(language, text, script_font):
    doc = _render_notes(language, text)
    page_text = doc[0].get_text()
    for words in ("Water Cycle", "evaporation", "condensation", "In summary:", "Student: Kid & <Co>", "Grade 5"):
        assert words in page_text, words
    embedded = {font[3].split("+")[-1] for font in doc[0].get_fonts()}  # [3] is the base font name
    assert f"{script_font}-Regular" in embedded
    assert f"{script_font}-Bold" in embedded


def test_tamil_word_with_english_letters_does_not_crash():
    """ReportLab shaped "DNAவின்" with one font and crashed before the per-font fix."""
    doc = _render_notes("ta", "DNAவின் பங்கு\nRNAக்கு மற்றும் DNAவின்")
    assert "DNA" in doc[0].get_text()


def test_translation_pdf_keeps_english_words():
    from app.api.routes.feature1 import _render_translation_pdf

    response = _render_translation_pdf(
        material={"title": "Water Cycle", "subject": "Science"},
        student={"name": "Kid", "grade_level": "5"},
        translated_text=TAMIL_NOTES.replace("# ", "## ", 1),
        target_language="ta",
    )
    page_text = fitz.open(stream=response.body, filetype="pdf")[0].get_text()
    assert "Water Cycle" in page_text
    assert "Translated Material" in page_text
    assert "In summary:" in page_text


@pytest.mark.parametrize(
    ("language", "notes", "script_font"),
    [("ta", TAMIL_NOTES, "NotoSansTamil"), ("si", SINHALA_NOTES, "NotoSansSinhala")],
)
def test_live_class_export_endpoint_keeps_both_scripts(api_client, student_id, language, notes, script_font):
    """The student's Download PDF button: POST /api/live-class/export with export_type notes."""
    import asyncio

    import aiosqlite

    from app.core.config import settings

    async def seed() -> None:
        async with aiosqlite.connect(settings.DB_PATH) as conn:
            await conn.execute(
                "INSERT INTO live_class_notes (session_id, target_language, notes_text, status) "
                "VALUES (?, ?, ?, 'ready')",
                ("lc-56", language, notes),
            )
            await conn.commit()

    asyncio.run(seed())
    r = api_client.post("/api/live-class/export", json={
        "session_id": "lc-56", "student_id": student_id, "export_type": "notes", "target_language": language})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    page = fitz.open(stream=r.content, filetype="pdf")[0]
    text = page.get_text()
    for words in ("Class Notes", "Water Cycle", "evaporation", "condensation", "Student: Amina", "Grade"):
        assert words in text, words
    embedded = {font[3].split("+")[-1] for font in page.get_fonts()}
    assert {f"{script_font}-Regular", f"{script_font}-Bold"} <= embedded
