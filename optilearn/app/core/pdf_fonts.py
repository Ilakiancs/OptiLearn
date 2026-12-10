"""
Fonts for ReportLab PDFs that mix a script language with English (issue #56).

No single bundled font covers everything a student's PDF can contain:
NotoSans has Latin letters but no Tamil or Sinhala, and NotoSansTamil has
Tamil but no Latin letters. A PDF built with one font per paragraph therefore
silently drops text: Tamil headings vanish, or English words in a Tamil body
vanish. Every PDF builder uses these helpers instead:

    fonts = load_pdf_fonts(language)
    style = ParagraphStyle("body", fontName=fonts.regular, shaping=1, ...)
    Paragraph(mixed_markup(text, fonts), style)
    Paragraph(mixed_markup(heading, fonts, bold=True), heading_style)

mixed_markup() escapes the text and wraps each run of characters in the font
that can draw it. Spaces and characters both fonts share (digits, punctuation)
stay in the current run so words are not cut into pieces.

Tamil and Sinhala also need text shaping (joining a consonant with its vowel
sign, drawing "கொ" or "කේ" in the right order). ReportLab does this when
uharfbuzz is installed and the paragraph style has shaping=1.
enable_mixed_font_shaping() fixes one ReportLab limitation: it shapes a whole
word with the first font in that word, so a word such as "DNAவின்" (English
letters directly followed by Tamil) crashes the PDF build. The fix shapes each
font's part of a word on its own.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger

FONTS_DIR = Path(__file__).resolve().parents[2] / "data" / "fonts"

LATIN_REGULAR = "NotoSans"
LATIN_BOLD = "NotoSans-Bold"

# language code -> (regular file, bold file or None). Bold files exist only for
# the Sri Lankan languages; other scripts use their regular font in bold text.
SCRIPT_FONT_FILES: dict[str, tuple[str, str | None]] = {
    "si": ("NotoSansSinhala-Regular.ttf", "NotoSansSinhala-Bold.ttf"),
    "ta": ("NotoSansTamil-Regular.ttf", "NotoSansTamil-Bold.ttf"),
    "ar": ("NotoSansArabic-Regular.ttf", None),
    "fa": ("NotoSansArabic-Regular.ttf", None),
    "ur": ("NotoSansArabic-Regular.ttf", None),
    "he": ("NotoSansArabic-Regular.ttf", None),
    "am": ("NotoSansEthiopic-Regular.ttf", None),
    "ti": ("NotoSansEthiopic-Regular.ttf", None),
    "hi": ("NotoSansDevanagari-Regular.ttf", None),
    "mr": ("NotoSansDevanagari-Regular.ttf", None),
    "ne": ("NotoSansDevanagari-Regular.ttf", None),
    "bn": ("NotoSansBengali-Regular.ttf", None),
    "my": ("NotoSansMyanmar-Regular.ttf", None),
    "th": ("NotoSansThai-Regular.ttf", None),
}

RTL_LANGUAGES = frozenset({"ar", "fa", "ur", "he", "yi"})


@dataclass(frozen=True)
class PdfFonts:
    """Registered ReportLab font names for one PDF's language."""

    latin: str
    latin_bold: str
    script: str | None = None
    script_bold: str | None = None
    # Code points each font can draw, used to pick a font per character.
    _coverage: dict[str, frozenset[int]] = field(default_factory=dict, repr=False, compare=False)

    @property
    def regular(self) -> str:
        """Base font for paragraph styles: the script font when there is one."""
        return self.script or self.latin

    @property
    def bold(self) -> str:
        return self.script_bold or self.script or self.latin_bold

    def covers(self, font_name: str, char: str) -> bool:
        cover = self._coverage.get(font_name)
        # Built-in fonts such as Helvetica have no coverage table: treat them as Latin.
        return ord(char) < 0x250 if cover is None else ord(char) in cover


def _register(font_name: str, path: Path, coverage: dict[str, frozenset[int]]) -> bool:
    """Register a TrueType font once and remember which characters it has."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if not path.exists():
        logger.warning("PDF font is missing: {}", path)
        return False
    try:
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(path)))
        font = pdfmetrics.getFont(font_name)
        coverage[font_name] = frozenset(font.face.charToGlyph)
        return True
    except Exception as exc:
        logger.warning("Could not register PDF font {}: {}", path, exc)
        return False


def load_pdf_fonts(language: str | None, fonts_dir: Path | None = None) -> PdfFonts:
    """Register the Latin font and the script font for `language`, if it needs one."""
    from reportlab.lib.fonts import addMapping

    fonts_dir = fonts_dir or FONTS_DIR
    coverage: dict[str, frozenset[int]] = {}
    enable_mixed_font_shaping()

    latin = LATIN_REGULAR if _register(LATIN_REGULAR, fonts_dir / "NotoSans-Regular.ttf", coverage) else "Helvetica"
    latin_bold = LATIN_BOLD if _register(LATIN_BOLD, fonts_dir / "NotoSans-Bold.ttf", coverage) else "Helvetica-Bold"
    if latin == LATIN_REGULAR:
        # Lets <b> inside a paragraph switch NotoSans to NotoSans-Bold.
        addMapping(latin, 0, 0, latin)
        addMapping(latin, 1, 0, latin_bold)

    script = script_bold = None
    code = (language or "").strip().lower().split("-")[0]
    files = SCRIPT_FONT_FILES.get(code)
    if files:
        regular_file, bold_file = files
        stem = Path(regular_file).stem.removesuffix("-Regular")
        if _register(stem, fonts_dir / regular_file, coverage):
            script = stem
            if bold_file and _register(f"{stem}-Bold", fonts_dir / bold_file, coverage):
                script_bold = f"{stem}-Bold"
            addMapping(script, 0, 0, script)
            addMapping(script, 1, 0, script_bold or script)

    return PdfFonts(latin=latin, latin_bold=latin_bold, script=script, script_bold=script_bold, _coverage=coverage)


def _font_for(char: str, fonts: PdfFonts, bold: bool) -> str | None:
    """The font to draw `char` in, or None when either font will do."""
    script = (fonts.script_bold or fonts.script) if bold else fonts.script
    latin = fonts.latin_bold if bold else fonts.latin
    if char.isspace():
        return None
    in_script = script is not None and fonts.covers(script, char)
    in_latin = fonts.covers(latin, char)
    if in_latin and char.isascii() and char.isalpha():
        # English letters always use NotoSans, even when the script font has its own
        # (Noto Sans Sinhala 3 does, with wider spacing), so English looks the same
        # in every PDF.
        return latin
    if in_script and in_latin:
        return None
    if in_script:
        return script
    if in_latin:
        return latin
    # Neither font has it: the script font is the better guess for a script language.
    return script or latin


def mixed_markup(text: object, fonts: PdfFonts, *, bold: bool = False) -> str:
    """Escape `text` for a ReportLab Paragraph and give each run the font that can draw it."""
    value = "" if text is None else str(text)
    if not value:
        return ""
    runs: list[list] = []  # [font name or None, text]
    for char in value:
        font = _font_for(char, fonts, bold)
        if runs and (font is None or runs[-1][0] in (None, font)):
            if runs[-1][0] is None:
                runs[-1][0] = font
            runs[-1][1] += char
        else:
            runs.append([font, char])
    default = fonts.bold if bold else fonts.regular
    return "".join(
        f'<font name="{font or default}">{html.escape(chunk, quote=False)}</font>'
        for font, chunk in runs
    )


_shaping_patched = False


def enable_mixed_font_shaping() -> None:
    """Make ReportLab shape each font's part of a word separately (see module docstring)."""
    global _shaping_patched
    if _shaping_patched:
        return
    try:
        from reportlab.pdfbase import pdfmetrics, ttfonts
        from reportlab.platypus import paragraph as rl_paragraph
    except ImportError:
        return
    original = getattr(ttfonts, "shapeFragWord", None)
    if original is None or not hasattr(rl_paragraph, "shapeFragWord"):
        logger.warning("This ReportLab version has no shapeFragWord; mixed-font words are not split.")
        return

    def shape_per_font(word, *args, **kwargs):
        if isinstance(word, ttfonts.ShapedFragWord):
            return word
        parts = list(word[1:])
        font_names = {frag.fontName for frag, _ in parts if not hasattr(frag, "cbDefn")}
        if len(font_names) <= 1:
            return original(word, *args, **kwargs)
        groups: list[list] = []  # [font name, [(frag, text), ...]]
        for frag, chunk in parts:
            name = None if hasattr(frag, "cbDefn") else frag.fontName
            if groups and (name is None or groups[-1][0] == name):
                groups[-1][1].append((frag, chunk))
            else:
                groups.append([name, [(frag, chunk)]])
        shaped_word = ttfonts.makeShapedFragWord(word)([])
        total_width = 0
        for _name, group in groups:
            width = sum(
                pdfmetrics.stringWidth(chunk, frag.fontName, frag.fontSize)
                for frag, chunk in group
                if not hasattr(frag, "cbDefn")
            )
            shaped = original(word.__class__([width, *group]), *args, **kwargs)
            total_width += shaped[0]
            shaped_word.extend(shaped[1:])
        shaped_word.insert(0, total_width)
        return shaped_word

    rl_paragraph.shapeFragWord = shape_per_font
    _shaping_patched = True


def shaping_available() -> bool:
    """True when ReportLab can join Tamil and Sinhala letters (uharfbuzz is installed)."""
    try:
        import uharfbuzz  # noqa: F401
    except ImportError:
        return False
    return True
