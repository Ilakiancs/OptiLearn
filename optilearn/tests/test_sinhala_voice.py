"""Sinhala read-aloud uses the Sinhala voice, never the English one."""

import asyncio
import io
import wave

import pytest

from app.services import sinhala_voice, tts_client
from app.services.sinhala_romanizer import sinhala_to_roman

META = {
    "char_to_id": {ch: i + 1 for i, ch in enumerate(" .,abcdefghijklmnoprstuvyæāēīōśşūǣḍḷṁṅṇṉṭ")},
    "blank_id": 0,
    "add_blank": True,
}


def test_romanizer_matches_published_spelling():
    assert sinhala_to_roman("ප්‍රභාසංශ්ලේෂණය") == "prabhāsaṁślēşaṇaya"
    assert sinhala_to_roman("ශාක ආහාර නිපදවයි.") == "śāka āhāra nipadavayi."
    assert sinhala_to_roman("හැඳින්වේ") == "hæṉdinvē"


def test_text_to_ids_adds_blanks_and_spells_numbers():
    ids = sinhala_voice.text_to_ids("ශාක 2", META)
    assert ids[0] == 0 and ids[-1] == 0 and ids[1::2].count(0) == 0
    id_to_char = {i: ch for ch, i in META["char_to_id"].items()}
    letters = "".join(id_to_char[x] for x in ids[1::2])
    assert letters == "śāka deka"  # "2" is read as දෙක


def _wav(frames: int, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes(b"\x01\x00" * frames)
    return buf.getvalue()


def test_join_wavs_adds_a_pause():
    joined = tts_client._join_wavs([_wav(100), _wav(200)])
    with wave.open(io.BytesIO(joined), "rb") as wf:
        assert wf.getnframes() == 300 + int(22050 * 0.25)
    assert tts_client._join_wavs([]) == b""


def test_sinhala_never_falls_back_to_the_english_voice(monkeypatch):
    monkeypatch.setattr(sinhala_voice, "available", lambda: False)

    def english(*_args):
        raise AssertionError("Sinhala text must not be read by the English voice")

    monkeypatch.setattr(tts_client, "_piper_speak_sync", english)

    async def run():
        assert await tts_client.speak("ශාක ආහාර නිපදවයි.", "si") == b""
        return [chunk async for chunk in tts_client.speak_sentences("ශාක. ආහාර.", "si")]

    assert asyncio.run(run()) == []


def test_sinhala_sentences_use_the_sinhala_voice(monkeypatch):
    spoken = []
    monkeypatch.setattr(sinhala_voice, "available", lambda: True)
    monkeypatch.setattr(sinhala_voice, "synthesize", lambda s: spoken.append(s) or _wav(10))

    async def run():
        return [chunk async for chunk in tts_client.speak_sentences("ශාක ආහාර නිපදවයි. ජලය වාෂ්ප වේ.", "si")]

    assert len(asyncio.run(run())) == 2
    assert spoken == ["ශාක ආහාර නිපදවයි.", "ජලය වාෂ්ප වේ."]


def test_tamil_voice_gets_number_words(monkeypatch):
    seen = {}

    class Tokenizer:
        def __call__(self, text, return_tensors):
            seen["text"] = text
            raise RuntimeError("stop here")

    monkeypatch.setitem(tts_client._mms_cache, "facebook/mms-tts-tam", (Tokenizer(), None))
    assert tts_client._mms_synthesise("8 கலங்கள்", "facebook/mms-tts-tam") == b""
    assert seen["text"] == "எட்டு கலங்கள்"


@pytest.mark.skipif(sinhala_voice.voice_dir() is None, reason="Sinhala voice not installed")
def test_installed_voice_speaks():
    wav = sinhala_voice.synthesize("ශාක ආහාර නිපදවයි.")
    with wave.open(io.BytesIO(wav), "rb") as wf:
        assert wf.getnframes() > wf.getframerate() // 2
