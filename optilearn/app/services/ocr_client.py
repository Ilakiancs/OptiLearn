"""
Offline OCR using PaddleOCR.

Extracts text from image bytes with no network call.
PaddleOCR downloads its models (~10-40 MB each) on first use per language
into ~/.paddleocr/ — subsequent calls are fully offline.

Usage:
    from app.services.ocr_client import extract_text
    text = extract_text(image_bytes, hint_lang="ar")
"""
from __future__ import annotations

import io
import re
from loguru import logger

# Unicode block of each language's own script, used to reject OCR or PDF text that
# came out in the wrong script (for example Sinhala read by the English model).
_SCRIPT_BLOCKS: dict[str, tuple[int, int]] = {
    "si": (0x0D80, 0x0DFF),
    "ta": (0x0B80, 0x0BFF),
    "ar": (0x0600, 0x06FF), "fa": (0x0600, 0x06FF), "ur": (0x0600, 0x06FF), "ps": (0x0600, 0x06FF),
    "hi": (0x0900, 0x097F), "mr": (0x0900, 0x097F), "ne": (0x0900, 0x097F),
    "bn": (0x0980, 0x09FF),
    "te": (0x0C00, 0x0C7F),
    "kn": (0x0C80, 0x0CFF),
    "ml": (0x0D00, 0x0D7F),
    "th": (0x0E00, 0x0E7F),
    "ru": (0x0400, 0x04FF), "uk": (0x0400, 0x04FF), "be": (0x0400, 0x04FF),
    "bg": (0x0400, 0x04FF), "sr": (0x0400, 0x04FF),
}

# A plain Latin word, optionally wrapped in quotes, brackets or ending punctuation.
_LATIN_WORD = re.compile(r"[\"'(\[“‘]*[A-Za-z][a-z]*(?:[-'’][A-Za-z]+)*[\"')\].,;:!?”’]*")
_VOWEL = re.compile(r"[aeiouyAEIOUY]")
_FORMULA_OR_UNIT = re.compile(r"[(\[]?(?:\d*(?:[A-Z][a-z]?\d*)+|\d+(?:\.\d+)?[a-z]{1,2})[)\].,;:]*")
# PaddleOCR reads real print at 0.9 to 1.0 confidence; Sinhala run through its
# English model came back at 0.5 to 0.7 when tested.
_MIN_MEAN_CONFIDENCE = 0.8


def extracted_text_usable(text: str | None, language: str | None = None) -> bool:
    """
    Return False when OCR or PDF text is clearly not real text.

    Two failure modes matter for Sri Lankan classrooms:
    - Sinhala or Tamil read by a model for another script comes back as Latin noise.
    - PDFs typed in legacy FM Sinhala or Bamini Tamil fonts extract as ASCII
      mojibake such as "m%Ndixl, Yak".
    When this returns False, callers send the page image to the vision model instead.
    """
    value = (text or "").strip()
    letters = [ch for ch in value if ch.isalpha()]
    if len(letters) < 3:
        return False

    code = (language or "").lower().split("-")[0]
    block = _SCRIPT_BLOCKS.get(code)
    if block:
        in_script = sum(1 for ch in letters if block[0] <= ord(ch) <= block[1])
        # Textbooks mix in English terms and formulae, so half is enough.
        return in_script / len(letters) >= 0.5

    latin = sum(1 for ch in letters if ch.isascii())
    if latin / len(letters) < 0.7:
        return True  # mostly another script: nothing to judge it by here

    words = junk = 0
    for tok in value.split():
        if len(tok) < 2 or not any(ch.isalpha() for ch in tok) or _FORMULA_OR_UNIT.fullmatch(tok):
            continue  # punctuation, single letters, CO2, C6H12O6, 5cm, 2x
        if _LATIN_WORD.fullmatch(tok) and _VOWEL.search(tok):
            words += 1
        else:
            junk += 1  # "adcse65s", "m%Ndixl", "qQ6": OCR noise or legacy-font codes
    if words + junk < 4:
        return True  # too little text to judge
    return words / (words + junk) >= 0.6

# PaddleOCR language codes for scripts used in refugee-classroom contexts.
# Latin-script languages (en, fr, sw, so, es, pt, de, …) all use "en".
_LANG_TO_PADDLE: dict[str, str] = {
    "ar": "arabic",
    "fa": "arabic",   # Persian — Arabic script
    "ur": "arabic",   # Urdu — Arabic script
    "he": "arabic",   # Hebrew — closest available
    "hi": "hi",
    "bn": "hi",       # Bengali — Devanagari fallback
    "mr": "hi",
    "ne": "hi",
    "ta": "ta",
    "te": "te",
    "kn": "ka",
    "ml": "ml",
    "th": "th",
    "ja": "japan",
    "ko": "korean",
    "zh": "ch",
    "ru": "cyrillic",
    "uk": "cyrillic",
    "be": "cyrillic",
    "bg": "cyrillic",
    "sr": "cyrillic",
}

# Cache initialised OCR instances (one per paddle-lang code)
_ocr_cache: dict[str, object] = {}


def _paddle_lang(hint_lang: str | None) -> str:
    if not hint_lang or hint_lang in ("unknown", "auto", "detect", ""):
        return "en"
    return _LANG_TO_PADDLE.get(hint_lang.lower().split("-")[0], "en")


def _get_ocr(lang: str):
    if lang not in _ocr_cache:
        from paddleocr import PaddleOCR  # lazy import — heavy
        logger.info("Initialising PaddleOCR (lang={})", lang)
        _ocr_cache[lang] = PaddleOCR(
            use_angle_cls=True,
            lang=lang,
            show_log=False,
        )
    return _ocr_cache[lang]


def warmup_models(langs: list[str] | None = None) -> None:
    """
    Pre-initialise PaddleOCR for the given paddle-lang codes so models are
    downloaded and cached before the first image upload arrives.

    Call this once at server startup in a background thread.
    Default langs cover the most common refugee-classroom scripts.
    """
    targets = langs or ["en", "arabic"]
    for lang in targets:
        try:
            _get_ocr(lang)
            logger.info("PaddleOCR warmup OK (lang={})", lang)
        except Exception as exc:
            logger.warning("PaddleOCR warmup failed for lang={}: {}", lang, exc)


def extract_text(image_bytes: bytes, hint_lang: str | None = None) -> str:
    """
    Run PaddleOCR on raw image bytes and return the concatenated text.

    Returns an empty string if PaddleOCR is not installed, the image has
    no readable text, or an error occurs — callers should fall back to
    the vision-model path in that case.
    """
    code = (hint_lang or "").lower().split("-")[0]
    if code == "si":
        # PaddleOCR has no Sinhala model; its English model turns Sinhala into Latin noise.
        logger.info("PaddleOCR has no Sinhala model; using the vision model instead")
        return ""
    try:
        import numpy as np
        from PIL import Image

        lang = _paddle_lang(hint_lang)
        ocr = _get_ocr(lang)

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img_arr = np.array(img)

        result = ocr.ocr(img_arr, cls=True)
        if not result or result[0] is None:
            logger.info("PaddleOCR returned no text (lang={})", lang)
            return ""

        lines: list[str] = []
        confidences: list[float] = []
        for detection in result[0]:
            if not detection or len(detection) < 2:
                continue
            text_conf = detection[1]
            if isinstance(text_conf, (list, tuple)) and len(text_conf) >= 1:
                text = str(text_conf[0]).strip()
                conf = float(text_conf[1]) if len(text_conf) > 1 else 1.0
                if text:
                    confidences.append(conf)
                if text and conf > 0.4:
                    lines.append(text)

        extracted = "\n".join(lines)
        mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
        logger.info("PaddleOCR: {} chars extracted (lang={}, mean confidence {:.2f})", len(extracted), lang, mean_conf)
        if extracted and mean_conf < _MIN_MEAN_CONFIDENCE:
            logger.info("PaddleOCR is unsure of this text (wrong script or a poor photo); using the vision model")
            return ""
        if extracted and not extracted_text_usable(extracted, hint_lang):
            logger.info("PaddleOCR text does not look like {} text; using the vision model", hint_lang or "real")
            return ""
        return extracted

    except ImportError:
        logger.warning("PaddleOCR not installed — skipping OCR (pip install paddleocr paddlepaddle)")
        return ""
    except Exception as exc:
        logger.error("PaddleOCR failed: {}", exc)
        return ""
