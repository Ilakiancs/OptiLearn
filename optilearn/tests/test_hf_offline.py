"""Regression tests for #53: cached Hugging Face models must load from disk, not by Hub id.

Loading by Hub id makes transformers 5 contact huggingface.co even when the model is
cached, which hangs for minutes and then fails when the classroom has no internet.
"""
import sys
import types

import pytest
from huggingface_hub import constants


@pytest.fixture
def hf_cache(tmp_path, monkeypatch):
    """A Hugging Face cache holding one snapshot per repo id given to add()."""
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))

    def add(repo_id):
        repo = tmp_path / f"models--{repo_id.replace('/', '--')}"
        snap = repo / "snapshots" / "abc123"
        snap.mkdir(parents=True)
        (snap / "config.json").write_text("{}")
        (repo / "refs").mkdir()
        (repo / "refs" / "main").write_text("abc123")
        return str(snap)

    return add


def test_cached_hub_id_resolves_to_its_local_snapshot(hf_cache):
    from app.core.hf_models import local_model_path

    snap = hf_cache("openai/whisper-tiny")
    assert local_model_path("openai/whisper-tiny") == snap
    assert local_model_path("not/cached") == "not/cached"


def test_sentence_transformers_short_name_resolves(hf_cache):
    from app.core.hf_models import local_model_path

    snap = hf_cache("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    assert local_model_path("paraphrase-multilingual-MiniLM-L12-v2") == snap


def test_whisper_loads_from_local_snapshot(hf_cache, monkeypatch):
    import asyncio

    from app.core.config import settings
    from app.services import whisper_client

    snap = hf_cache("openai/whisper-tiny")
    monkeypatch.setattr(settings, "WHISPER_HF_MODEL", "openai/whisper-tiny")
    monkeypatch.setattr(whisper_client, "_asr_pipeline", None)
    seen = {}

    def fake_pipeline(task, model, **kwargs):
        seen["model"] = model
        return object()

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(pipeline=fake_pipeline))
    asyncio.run(whisper_client._get_asr_pipeline())
    assert seen["model"] == snap


def test_mms_tts_loads_from_local_snapshot(hf_cache, monkeypatch):
    from app.services import tts_client

    snap = hf_cache("facebook/mms-tts-tam")
    seen = []

    class Fake:
        is_uroman = False

        @classmethod
        def from_pretrained(cls, ref, **kwargs):
            seen.append(ref)
            return cls()

        def eval(self):
            return self

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(VitsModel=Fake, VitsTokenizer=Fake))
    monkeypatch.setattr(tts_client, "_mms_cache", {})
    assert tts_client._get_mms_model("facebook/mms-tts-tam") is not None
    assert seen == [snap, snap]


def test_embedding_model_resolves_to_local_snapshot(hf_cache, monkeypatch):
    from app.services import faiss_store

    snap = hf_cache("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    assert faiss_store._resolve_model_ref("paraphrase-multilingual-MiniLM-L12-v2", "embeddings") == snap
