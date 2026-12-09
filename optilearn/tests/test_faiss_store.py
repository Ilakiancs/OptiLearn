"""The curriculum index survives restarts, uploads and a change of embedding model."""

import json

import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

from app.core.config import settings  # noqa: E402
from app.services import faiss_store  # noqa: E402


class FakeModel:
    """Deterministic 8-dimensional embeddings; records what it was asked to embed."""

    def __init__(self):
        self.seen: list[str] = []

    def get_sentence_embedding_dimension(self):
        return 8

    def encode(self, texts, convert_to_numpy=True, normalize_embeddings=False, batch_size=32):
        self.seen.extend(texts)
        out = np.zeros((len(texts), 8), dtype=np.float32)
        for i, text in enumerate(texts):
            out[i, sum(map(ord, text)) % 8] = 1.0
        return out


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FAISS_INDEX_PATH", str(tmp_path / "curriculum.index"))
    monkeypatch.setattr(settings, "FAISS_META_PATH", str(tmp_path / "curriculum_meta.json"))
    model = FakeModel()
    monkeypatch.setattr(faiss_store, "_embed_model", model)
    monkeypatch.setattr(faiss_store, "_index", None)
    monkeypatch.setattr(faiss_store, "_meta", None)
    return model


def _old_index(passages):
    """An index as written by earlier versions: no model marker file."""
    index = faiss.IndexFlatL2(8)
    index.add(np.ones((len(passages), 8), dtype=np.float32))
    faiss.write_index(index, settings.FAISS_INDEX_PATH)
    with open(settings.FAISS_META_PATH, "w", encoding="utf-8") as fh:
        json.dump([{"text": t, "source": "lesson.txt"} for t in passages], fh)


def test_old_index_is_reembedded_with_the_new_model(store, monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MODEL", "intfloat/multilingual-e5-small")
    _old_index(["Plants make food from sunlight.", "Teacher upload about fractions."])
    assert faiss_store._load()
    assert faiss_store._index.ntotal == 2
    assert store.seen == ["passage: Plants make food from sunlight.", "passage: Teacher upload about fractions."]
    marker = json.load(open(settings.FAISS_INDEX_PATH + ".model.json", encoding="utf-8"))
    assert marker == {"model": "multilingual-e5-small", "format": 2}
    # The texts, including uploads, are kept as they were.
    assert [m["text"] for m in json.load(open(settings.FAISS_META_PATH, encoding="utf-8"))] == [
        "Plants make food from sunlight.", "Teacher upload about fractions."]


def test_current_index_is_not_reembedded(store):
    _old_index(["Plants make food."])
    faiss_store.write_index_marker()
    assert faiss_store._load()
    assert store.seen == []


def test_upload_after_restart_keeps_the_curriculum(store):
    _old_index(["Lesson one.", "Lesson two."])
    faiss_store.write_index_marker()
    assert faiss_store.add_passages([{"text": "New upload.", "source": "upload"}]) == 1
    assert faiss.read_index(settings.FAISS_INDEX_PATH).ntotal == 3
    assert len(json.load(open(settings.FAISS_META_PATH, encoding="utf-8"))) == 3


def test_queries_use_the_query_prefix_for_e5(store, monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MODEL", "models/embeddings/multilingual-e5-small")
    _old_index(["Plants make food."])
    faiss_store.write_index_marker()
    faiss_store.query("ප්‍රභාසංශ්ලේෂණය යනු කුමක්ද?", grade_level=6)
    assert store.seen[-1] == "query: ප්‍රභාසංශ්ලේෂණය යනු කුමක්ද?"


def test_other_models_get_no_prefix(store, monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
    assert faiss_store._prefix("query") == "" and faiss_store._prefix("passage") == ""
