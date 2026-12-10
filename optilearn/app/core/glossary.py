"""School subject terms for Sinhala and Tamil, from the official trilingual glossaries.

The small local model often invents, transliterates or drops academic terms in
Sinhala and Tamil (for example "photosynthesis"). Every feature that writes Sinhala
or Tamil passes the English source text through `glossary_lines`, so the prompt
carries the standard term for each subject word that actually appears, and
`missing_terms` can check the output used them.

The terms come from glossary/school_terms.json, built by
scripts/glossary/build_glossary.py from the Department of Official Languages,
Sri Lanka. A teacher-reviewed file (glossary/school_terms_reviewed.json, same
format) overrides it entry by entry when present.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from loguru import logger

from app.core.languages import normalize_language_code

_DIR = Path(__file__).resolve().parent / "glossary"
GLOSSARY_LANGUAGES = ("si", "ta")
_MAX_TERMS = 25


@lru_cache(maxsize=1)
def _entries() -> list[dict]:
    merged: dict[str, dict] = {}
    for name in ("school_terms.json", "school_terms_reviewed.json"):
        path = _DIR / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("Could not read glossary {}: {}", path.name, exc)
            continue
        for entry in data.get("terms", []):
            english = (entry.get("en") or "").strip().lower()
            if english:
                merged[english] = {**merged.get(english, {}), **entry}
    # A term borrowed from a related glossary (Engineering for "division", say) can carry
    # another field's meaning: the Tamil there is பிரிவு (a section), not the maths
    # வகுத்தல். Those wait for a reviewer to confirm them before the app uses them.
    merged = {k: e for k, e in merged.items() if e.get("reviewed") or not e.get("related_glossary")}
    # Longest first, so "carbon dioxide" is matched before "carbon".
    return sorted(merged.values(), key=lambda e: -len(e["en"]))


@lru_cache(maxsize=512)
def _pattern(english: str) -> re.Pattern:
    words = [re.escape(w) for w in english.lower().split()]
    # Allow simple English plurals on the last word: cell/cells, process/processes, body/bodies.
    last = words[-1]
    if last.endswith("y"):
        last = f"(?:{last}|{last[:-1]}ies)"
    else:
        last = f"{last}(?:s|es)?"
    return re.compile(r"\b" + r"\s+".join([*words[:-1], last]) + r"\b", re.IGNORECASE)


def _find(entry: dict, text: str, target_code: str) -> tuple[tuple[int, int], str] | None:
    """Where the entry's term occurs in the source text, in English, Sinhala or Tamil."""
    match = _pattern(entry["en"]).search(text)
    if match:
        return match.span(), entry["en"]
    for code in GLOSSARY_LANGUAGES:
        term = (entry.get(code) or "").strip()
        stem = _stem(term, code).replace("‍", "") if term else ""
        if len(stem) >= 3:
            index = text.find(stem)
            if index >= 0:
                # A term already in the output language is labelled by its English name,
                # so the line still reads "photosynthesis = ප්‍රභාසංශ්ලේෂණය".
                return (index, index + len(stem)), entry["en"] if code == target_code else term
    return None


def terms_for(text: str, language: str | None, limit: int = _MAX_TERMS) -> list[tuple[str, str]]:
    """(source term, target term) pairs for glossary terms that appear in the source text.

    The source may be English, Sinhala or Tamil; the target is Sinhala, Tamil or English.
    """
    code = normalize_language_code(language)
    if code not in (*GLOSSARY_LANGUAGES, "en") or not text:
        return []
    text = text.replace("‍", "")
    found: list[tuple[str, str]] = []
    covered: list[tuple[int, int]] = []
    for entry in _entries():
        target = entry["en"] if code == "en" else (entry.get(code) or "").strip()
        if not target:
            continue
        hit = _find(entry, text, code)
        if hit is None:
            continue
        span, source_term = hit
        if code == "en" and source_term == entry["en"]:
            continue  # English to English needs no glossary
        if any(start <= span[0] and span[1] <= end for start, end in covered):
            continue  # "carbon" inside "carbon dioxide" is already covered
        covered.append(span)
        found.append((source_term, target))
        if len(found) >= limit:
            break
    return found


def glossary_lines(text: str, language: str | None) -> str:
    """Prompt lines like "- photosynthesis = ප්‍රභාසංශ්ලේෂණය", or "" when nothing applies."""
    return "\n".join(f"- {english} = {target}" for english, target in terms_for(text, language))


def glossary_language(preferred: str | None, text: str) -> str:
    """Language whose glossary applies: the classroom language, otherwise the script in the text.

    A Sinhala classroom stays on the Sinhala glossary even when the question is typed in
    English. An English classroom switches when the person writes Sinhala or Tamil, or
    asks for one of those languages by name.
    """
    code = normalize_language_code(preferred)
    if code in GLOSSARY_LANGUAGES:
        return code
    sinhala = len(re.findall(r"[\u0D80-\u0DFF]", text or ""))
    tamil = len(re.findall(r"[\u0B80-\u0BFF]", text or ""))
    if sinhala or tamil:
        return "si" if sinhala >= tamil else "ta"
    lowered = (text or "").lower()
    if "sinhala" in lowered:
        return "si"
    if "tamil" in lowered:
        return "ta"
    return code or "en"


def glossary_prompt_block(text: str, language: str | None) -> str:
    """A self-contained instruction block for prompts that have no glossary slot."""
    lines = glossary_lines(text, language)
    if not lines:
        return ""
    return (
        "Use these standard Sri Lankan school terms exactly for these subject words "
        "(from the official Department of Official Languages glossaries):\n" + lines + "\n"
    )


def _stem(term: str, code: str) -> str:
    """Drop the final letter cluster so inflected forms still count as using the term.

    Sinhala nouns change their ending (ප්‍රභාසංශ්ලේෂණය -> ප්‍රභාසංශ්ලේෂණයේදී) and so do
    Tamil ones (ஒளித்தொகுப்பு -> ஒளித்தொகுப்பின்).
    """
    word = term.split(";")[0].strip()
    if len(word) < 3:
        return word
    if code == "si":
        stem = re.sub(r"[්-ෟෲෳ]*ය?$", "", word)
    elif code == "ta":
        # Nouns ending in -ம் take -த்த- before case endings (கலம் -> கலத்தின்).
        stem = word[:-2] if word.endswith("ம்") else re.sub(r"[ா-்]$", "", word)
    else:
        stem = word
    return stem if len(stem) >= 2 else word


def missing_terms(source_text: str, output: str, language: str | None) -> list[tuple[str, str]]:
    """Glossary terms that the English source used but the output does not contain."""
    code = normalize_language_code(language)
    if not output:
        return []
    compact_output = output.replace("‍", "")
    missing = []
    for source_term, target in terms_for(source_text, code):
        if code == "en":
            present = _pattern(target).search(compact_output) is not None
        else:
            present = _stem(target, code).replace("‍", "") in compact_output
        if not present:
            missing.append((source_term, target))
    return missing


def missing_terms_note(missing: list[tuple[str, str]]) -> str:
    """A retry instruction naming the terms the previous output left out or changed."""
    if not missing:
        return ""
    pairs = "; ".join(f"{english} = {target}" for english, target in missing)
    return (
        "Quality correction: the previous output did not use the standard school terms for: "
        f"{pairs}. Rewrite it using exactly these terms, keeping every other idea.\n"
    )
