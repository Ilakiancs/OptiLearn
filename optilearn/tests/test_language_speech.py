"""Sinhala and Tamil lessons are transcribed with models trained for those languages."""

import asyncio

import pytest

from app.core.config import settings
from app.services import whisper_client


@pytest.fixture
def fake_models(tmp_path, monkeypatch):
    folders = {}
    for code in ("si", "ta"):
        folder = tmp_path / code
        folder.mkdir()
        folders[settings.WHISPER_LANGUAGE_MODELS[code]] = str(folder)
    monkeypatch.setattr(whisper_client, "local_model_path", lambda ref: folders.get(ref, ref))
    monkeypatch.setattr(whisper_client, "_language_failed", set())
    return folders


def _calls(monkeypatch):
    calls = []

    async def fake(audio, hint, model_path=None):
        calls.append((hint, model_path))
        return "ok"

    monkeypatch.setattr(whisper_client, "_transcribe_with_transformers", fake)
    monkeypatch.setattr(settings, "WHISPER_BINARY", "missing-whisper-binary")
    return calls


def test_sinhala_and_tamil_use_their_own_models(fake_models, monkeypatch):
    calls = _calls(monkeypatch)
    for code in ("si", "ta", "si-LK"):
        asyncio.run(whisper_client.transcribe_chunk(b"wav", code))
    si, ta = (fake_models[settings.WHISPER_LANGUAGE_MODELS[c]] for c in ("si", "ta"))
    assert calls == [("si", si), ("ta", ta), ("si-LK", si)]


def test_other_languages_use_the_default_model(fake_models, monkeypatch):
    calls = _calls(monkeypatch)
    asyncio.run(whisper_client.transcribe_chunk(b"wav", "ar"))
    asyncio.run(whisper_client.transcribe_chunk(b"wav", None))
    assert calls == [("ar", None), (None, None)]


def test_missing_model_falls_back(monkeypatch):
    monkeypatch.setattr(whisper_client, "local_model_path", lambda ref: ref)  # not downloaded
    calls = _calls(monkeypatch)
    asyncio.run(whisper_client.transcribe_chunk(b"wav", "si"))
    assert calls == [("si", None)]


def test_model_that_fails_to_load_is_not_retried(fake_models, monkeypatch):
    si = fake_models[settings.WHISPER_LANGUAGE_MODELS["si"]]
    monkeypatch.setattr(whisper_client, "_language_pipelines", {})
    # The folder has no model files, like a broken download.
    with pytest.raises(Exception):
        asyncio.run(whisper_client._get_language_pipeline(si))
    assert whisper_client.language_model_path("si") is None


def test_status_reports_language_models(fake_models):
    assert whisper_client.get_transcriber_status()["language_models"] == {"si": True, "ta": True}


def test_old_fine_tune_gets_language_tokens(monkeypatch):
    from transformers import GenerationConfig

    reference = GenerationConfig(lang_to_id={"<|si|>": 50300, "<|ta|>": 50287}, task_to_id={"transcribe": 50359},
                                 is_multilingual=True, no_timestamps_token_id=50363)
    monkeypatch.setattr(GenerationConfig, "from_pretrained", staticmethod(lambda _ref: reference))

    class Model:
        generation_config = GenerationConfig(forced_decoder_ids=[[1, 50287]])

    whisper_client._ensure_language_tokens(Model, "openai/whisper-tiny")
    assert Model.generation_config.lang_to_id["<|ta|>"] == 50287
    assert Model.generation_config.forced_decoder_ids is None
