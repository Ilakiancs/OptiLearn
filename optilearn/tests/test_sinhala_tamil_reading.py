"""Sinhala and Tamil pages that OCR or PDF text extraction cannot read go to the vision model."""

import pytest

from app.services import ocr_client
from app.services.ocr_client import extracted_text_usable

SINHALA = "ශාක සූර්යාලෝකය, ජලය සහ කාබන් ඩයොක්සයිඩ් භාවිත කර ආහාර නිපදවයි. මෙය ප්‍රභාසංශ්ලේෂණය (photosynthesis) ලෙස හැඳින්වේ."
TAMIL = "தாவரங்கள் சூரிய ஒளி, நீர் மற்றும் காபனீரொட்சைட்டைப் பயன்படுத்தி உணவைத் தயாரிக்கின்றன. இது ஒளித்தொகுப்பு எனப்படும்."
ENGLISH = "Plants use sunlight, water and carbon dioxide to make food. This process is called photosynthesis."
FORMULA = "The equation 6CO2 + 6H2O -> C6H12O6 + 6O2 shows how green plants make glucose in sunlight."
# Sinhala typed in a legacy FM font: the PDF text layer holds these ASCII codes.
FM_MOJIBAKE = "YS% ,xldfõ mdie,a ;=< isiqka b.ekqu ,nhs' mdGud,dj wdrïN jQ w;r .=re jre l,ska meñKs'"
# Sinhala photo read by the English OCR model.
OCR_NOISE = "e@ 8oe G;d ewnd0 qO]c 2a#r Kgl@ x;Pv ;]a"
# Real PaddleOCR 2.7 output: Sinhala and Tamil photos read by its English model.
PADDLE_SINHALA_AS_EN = "G adcse65s, aecs esc @s accs5aJ\noDo a6 qQ6 3aeD3. cO a8DCcs"
PADDLE_TAMIL_AS_EN = "@6fg568\n5T6Jri86i FDfu 6, bj bnn\n8T6oiJGrL&6oLL60 W6oTL5gl 2 600T6u605\n5urfla58l6rm60T."


@pytest.mark.parametrize(
    "text, language",
    [
        (SINHALA, "si"),
        (SINHALA, None),
        (TAMIL, "ta"),
        (TAMIL, "auto"),
        (ENGLISH, None),
        (ENGLISH, "en"),
        (FORMULA, None),
        ("Photosynthesis", None),
    ],
)
def test_real_text_is_kept(text, language):
    assert extracted_text_usable(text, language)


@pytest.mark.parametrize(
    "text, language",
    [
        ("", None),
        ("   ", "si"),
        (ENGLISH, "si"),
        (OCR_NOISE, "si"),
        (SINHALA, "ta"),
        (TAMIL, "si"),
        (FM_MOJIBAKE, None),
        (FM_MOJIBAKE, "en"),
        (OCR_NOISE + " " + OCR_NOISE, None),
        (PADDLE_SINHALA_AS_EN, None),
        (PADDLE_TAMIL_AS_EN, None),
        (PADDLE_TAMIL_AS_EN, "ta"),
    ],
)
def test_unreadable_text_is_rejected(text, language):
    assert not extracted_text_usable(text, language)


class _FakePaddle:
    def __init__(self, lines):
        self.lines = lines

    def ocr(self, _image, cls=True):
        return [[[None, (text, conf)] for text, conf in self.lines]]


def _png():
    import io
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_unsure_paddle_result_goes_to_vision(monkeypatch):
    # Confidences seen when PaddleOCR's English model read a Sinhala page.
    fake = _FakePaddle([("Plants use sunlight", 0.62), ("and water to make food", 0.66)])
    monkeypatch.setattr(ocr_client, "_get_ocr", lambda _lang: fake)
    assert ocr_client.extract_text(_png(), None) == ""


def test_confident_paddle_result_is_kept(monkeypatch):
    fake = _FakePaddle([("Plants use sunlight", 0.99), ("and water to make food", 0.97)])
    monkeypatch.setattr(ocr_client, "_get_ocr", lambda _lang: fake)
    assert ocr_client.extract_text(_png(), None) == "Plants use sunlight\nand water to make food"


def test_sinhala_photo_skips_paddle(monkeypatch):
    def fail(_lang):
        raise AssertionError("PaddleOCR has no Sinhala model and must not be used")

    monkeypatch.setattr(ocr_client, "_get_ocr", fail)
    assert ocr_client.extract_text(b"not an image", "si") == ""


def _pdf_page(text):
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=11)
    return doc, page


def test_pdf_legacy_font_page_goes_to_vision():
    from app.api.routes.feature1 import _extract_pdf_page_text

    doc, page = _pdf_page(FM_MOJIBAKE + "\n" + FM_MOJIBAKE)
    assert _extract_pdf_page_text(page, 1) == ""
    doc.close()


def test_pdf_english_page_keeps_its_text():
    from app.api.routes.feature1 import _extract_pdf_page_text

    doc, page = _pdf_page(ENGLISH + "\n" + FORMULA)
    assert "photosynthesis" in _extract_pdf_page_text(page, 1)
    doc.close()


def test_pdf_page_renders_for_vision(tmp_path):
    fitz = pytest.importorskip("fitz")
    from app.api.routes.feature1 import _pdf_page_image_b64

    path = tmp_path / "scan.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    assert _pdf_page_image_b64(str(path), 1).startswith("/9j/")  # JPEG
    assert _pdf_page_image_b64(str(path), 5) == ""
