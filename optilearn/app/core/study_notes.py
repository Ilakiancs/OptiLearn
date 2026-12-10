"""
Shared formatting for generated study notes (class notes and Live Class notes).

Every piece of fixed text that ends up inside a student's notes lives here, keyed
by language, so the model prompt, the fallback notes, the quality check and the
read-time cleanup all agree. Route code must not write English labels such as
"In summary:" into notes itself; it calls these helpers instead (a test enforces
this).

The summary section is a normal "## <heading>" markdown heading, so the
frontend renders it like any other heading in every language.
"""
from __future__ import annotations

import re

from app.core.languages import language_display_name, normalize_language_code
from app.core.text_formatting import normalize_ai_output

# Heading of the closing summary section, in the notes' own language.
# Add a language here to get an exact, checked heading for it. Languages that are
# not listed still get a localized heading from the model (see
# summary_section_instruction); only the offline fallback notes use English then.
SUMMARY_HEADINGS: dict[str, str] = {
    "en": "In summary",
    "si": "සාරාංශය",
    "ta": "சுருக்கம்",
    "ar": "الخلاصة",
    "fa": "خلاصه",
    "ps": "لنډیز",
    "ur": "خلاصہ",
    "hi": "सारांश",
    "ne": "सारांश",
    "bn": "সারসংক্ষেপ",
    "fr": "En résumé",
    "es": "En resumen",
    "pt": "Em resumo",
    "de": "Zusammenfassung",
    "it": "In sintesi",
    "tr": "Özet",
    "ru": "Итог",
    "uk": "Підсумок",
    "sw": "Kwa muhtasari",
    "zh": "总结",
    "zh-tw": "總結",
    "ja": "まとめ",
    "ko": "요약",
}

# Other fixed labels used only by the offline fallback notes. These follow the
# wording already used for these phrases in the app's si/ta interface strings.
_FALLBACK_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "title": "Study notes",
        "preparing": "Study notes are being prepared from the captured lesson.",
    },
    "si": {
        "title": "අධ්‍යයන සටහන්",
        "preparing": "අධ්‍යයන සටහන් සූදානම් කරමින්.",
    },
    "ta": {
        "title": "படிப்புக் குறிப்புகள்",
        "preparing": "படிப்புக் குறிப்புகள் தயாராகின்றன.",
    },
}

# English wordings the model (or older stored notes) may use for the summary.
_ENGLISH_SUMMARY_WORDINGS = frozenset({
    "in summary",
    "summary",
    "to summarize",
    "to summarise",
})

_HEADING_MARKUP = re.compile(r"^\s*(?:#{1,6}\s*)?[*_]*\s*(.*?)\s*[*_]*\s*[:：\-–—]?\s*[*_]*\s*$")


def _code(language: str | None) -> str:
    return normalize_language_code(language)


def summary_heading(language: str | None) -> str:
    """Summary heading for a language; English only when the language has no entry."""
    code = _code(language)
    return SUMMARY_HEADINGS.get(code) or SUMMARY_HEADINGS["en"]


def has_known_summary_heading(language: str | None) -> bool:
    return _code(language) in SUMMARY_HEADINGS


def summary_section_instruction(language: str | None) -> str:
    """Prompt line telling the model how to write the closing summary section."""
    code = _code(language)
    if code == "en":
        return 'End with a final section whose heading line is exactly "## In summary", followed by 3-5 bullet-point key takeaways.'
    name = language_display_name(code)
    if code in SUMMARY_HEADINGS:
        return (
            f'End with a final section whose heading line is exactly "## {SUMMARY_HEADINGS[code]}" '
            f'("In summary" in {name}), followed by 3-5 bullet-point key takeaways. '
            "Do not write this heading in English."
        )
    return (
        f'End with a final "##" section whose heading is the {name} words for "In summary" '
        "(never English), followed by 3-5 bullet-point key takeaways."
    )


def _heading_text(line: str) -> str:
    match = _HEADING_MARKUP.match(line)
    return (match.group(1) if match else line).strip().casefold()


def _is_summary_line(line: str, code: str) -> bool:
    if not line.strip() or line.lstrip().startswith(("-", "•")):
        return False
    text = _heading_text(line)
    if not text:
        return False
    if text in _ENGLISH_SUMMARY_WORDINGS:
        return True
    heading = SUMMARY_HEADINGS.get(code)
    return bool(heading) and text == heading.casefold()


def localize_summary_heading(notes: str, language: str | None) -> str:
    """
    Rewrite the summary heading line as "## <heading in the notes' language>".

    Catches a model that answered with an English "In summary:" anyway, and
    fixes notes stored before summary headings were localized. Languages without
    a known heading are returned unchanged.
    """
    code = _code(language)
    if not notes or code not in SUMMARY_HEADINGS:
        return notes
    target = f"## {SUMMARY_HEADINGS[code]}"
    lines = notes.split("\n")
    return "\n".join(target if _is_summary_line(line, code) else line for line in lines)


def has_summary_section(notes: str, language: str | None) -> bool:
    """
    True when the notes contain their summary section.

    For languages without a known heading the model picks its own wording, which
    cannot be matched, so the heading is not required there.
    """
    code = _code(language)
    if code not in SUMMARY_HEADINGS:
        return True
    return any(_is_summary_line(line, code) for line in (notes or "").split("\n"))


def _word_count(text: str) -> int:
    return len([part for part in re.split(r"\s+", text.strip()) if part])


def notes_need_more_coverage(notes: str, transcript: str, language: str | None) -> bool:
    """True when model notes are missing the summary or are too short for the lesson."""
    if not (notes or "").strip():
        return True
    if not has_summary_section(notes, language):
        return True
    transcript_words = _word_count(transcript)
    notes_words = _word_count(notes)
    if transcript_words < 80:
        return notes_words < 50
    return notes_words < min(260, max(120, transcript_words // 3))


def fallback_notes(transcript: str, language: str | None) -> str:
    """Structured notes built from the transcript itself, for when the model fails."""
    code = _code(language)
    labels = _FALLBACK_LABELS.get(code, _FALLBACK_LABELS["en"])
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", transcript or "")
        if len(s.strip()) > 8
    ]
    if not sentences and (transcript or "").strip():
        sentences = [transcript.strip()]
    if not sentences:
        return f"## {labels['title']}\n- {labels['preparing']}"

    lines: list[str] = []
    group_size = 4
    for start in range(0, min(len(sentences), 28), group_size):
        group = sentences[start:start + group_size]
        heading = " ".join(group[0].split()[:8]).strip(" .,:;")
        if lines:
            lines.append("")
        lines.append(f"## {heading or labels['title']}")
        lines.extend(f"- {point}" for point in group if point)

    step = max(1, len(sentences) // 5)
    summary = [sentences[i] for i in range(0, len(sentences), step)][:5]
    lines.append("")
    lines.append(f"## {summary_heading(code)}")
    lines.extend(f"- {point}" for point in summary if point)
    return "\n".join(lines).strip()


def finalize_notes(model_notes: str, transcript: str, language: str | None) -> str:
    """
    Turn raw model output into the notes we store.

    Localizes the summary heading, falls back to transcript-based notes when the
    model returned nothing, and appends them when the model's notes are thin.
    """
    notes = localize_summary_heading(normalize_ai_output(model_notes), language).strip()
    if not notes:
        notes = fallback_notes(transcript, language)
    elif notes_need_more_coverage(notes, transcript, language):
        notes = f"{notes}\n\n{fallback_notes(transcript, language)}".strip()
    return normalize_ai_output(notes)


def notes_for_display(stored_notes: str | None, language: str | None) -> str:
    """Clean stored notes for an API response, localizing older summary headings."""
    return localize_summary_heading(normalize_ai_output(stored_notes), language)
