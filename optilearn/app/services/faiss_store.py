"""
app/services/faiss_store.py — lazy-loaded FAISS index singleton.

Exposes a single public function:
    query(topic, grade_level, k=3) -> list[dict]

If the index file does not exist, logs a warning and returns [] without crashing.
"""
from __future__ import annotations

import json
import os
import re
import threading
from typing import Any

import numpy as np
from loguru import logger

from app.core.config import settings
from app.core.hf_models import local_model_path

# ──────────────────────────────────────────────────────────────
# Lazy singleton state
# ──────────────────────────────────────────────────────────────
_store_lock = threading.Lock()

_index: Any | None = None
_meta: list[dict] | None = None
_embed_model: Any | None = None
_embed_error = ""
_embed_resolved_model = ""


def _offline_env() -> None:
    """Tell Hugging Face libraries not to use the network in classroom mode."""
    if settings.HF_LOCAL_FILES_ONLY:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"


def _resolve_model_ref(model_ref: str, group: str) -> str:
    """Prefer explicit local folders while still allowing a fully cached HF id."""
    path = os.path.expanduser(model_ref)
    if os.path.exists(path):
        return path

    leaf = model_ref.rsplit("/", 1)[-1]
    slug = model_ref.replace("/", "-")
    for name in (leaf, slug):
        candidate = os.path.join(".", "models", group, name)
        if os.path.exists(candidate):
            return candidate
    return local_model_path(model_ref)


# Index format: 2 = normalised vectors with the model's query/passage prefixes.
_INDEX_FORMAT = 2


def _model_name() -> str:
    """The embedding model's own name, the same for a Hub id and a bundled folder."""
    return os.path.basename(settings.EMBED_MODEL.rstrip("/\\"))


def _prefix(kind: str) -> str:
    # E5 models were trained with these prefixes and retrieve worse without them.
    if re.search(r"(^|[-_])e5([-_]|$)", _model_name().lower()):
        return "query: " if kind == "query" else "passage: "
    return ""


def encode(model: Any, texts: list[str], kind: str) -> np.ndarray:
    """Embed queries (kind="query") or passages (kind="passage") for the index."""
    prefix = _prefix(kind)
    vectors = model.encode([prefix + t for t in texts], convert_to_numpy=True,
                           normalize_embeddings=True, batch_size=32)
    return np.asarray(vectors, dtype=np.float32)


def _marker_path() -> str:
    return settings.FAISS_INDEX_PATH + ".model.json"


def index_signature() -> dict:
    return {"model": _model_name(), "format": _INDEX_FORMAT}


def write_index_marker() -> None:
    with open(_marker_path(), "w", encoding="utf-8") as fh:
        json.dump(index_signature(), fh)


def _index_is_current() -> bool:
    try:
        with open(_marker_path(), encoding="utf-8") as fh:
            return json.load(fh) == index_signature()
    except (OSError, ValueError):
        return False  # built before the marker existed, by the old default model


def _reembed_all() -> None:
    """Rebuild the vectors from the stored passage texts after the model changed.

    The metadata keeps every passage's text, including teacher uploads, so nothing
    has to be uploaded again. Caller holds _store_lock.
    """
    global _index  # noqa: PLW0603
    import faiss

    texts = [m.get("text", "") for m in (_meta or [])]
    logger.info("Embedding model changed to {}: re-indexing {} passages", _model_name(), len(texts))
    vectors = encode(_embed_model, texts, "passage") if texts else np.zeros((0, 1), dtype=np.float32)
    index = faiss.IndexFlatL2(vectors.shape[1] if texts else _embed_model.get_sentence_embedding_dimension())
    if texts:
        index.add(vectors)
    faiss.write_index(index, settings.FAISS_INDEX_PATH)
    write_index_marker()
    _index = index
    logger.info("Re-indexing done.")


def _load_embed_model() -> Any | None:
    """Load the embedding model without contacting Hugging Face."""
    global _embed_error, _embed_model, _embed_resolved_model  # noqa: PLW0603

    # Fast path: model already loaded — no lock needed.
    if _embed_model is not None:
        return _embed_model

    with _store_lock:
        # Re-check after acquiring the lock (double-checked locking pattern).
        if _embed_model is not None:
            return _embed_model

        _offline_env()
        _embed_resolved_model = _resolve_model_ref(settings.EMBED_MODEL, "embeddings")
        try:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model: {}", _embed_resolved_model)
            _embed_model = SentenceTransformer(
                _embed_resolved_model,
                local_files_only=settings.HF_LOCAL_FILES_ONLY,
            )
            _embed_error = ""
            logger.info("Embedding model ready.")
            return _embed_model
        except Exception as exc:
            _embed_error = (
                f"{exc!r}. Download it once while online with "
                "`python scripts/download_models.py`, or set EMBED_MODEL to a local folder."
            )
            logger.warning("Embedding model unavailable; vector indexing disabled: {}", _embed_error)
            return None


def get_embed_status() -> dict[str, Any]:
    """Return embedding readiness without triggering a model load."""
    resolved = _embed_resolved_model or _resolve_model_ref(settings.EMBED_MODEL, "embeddings")
    return {
        "ready": _embed_model is not None,
        "model": settings.EMBED_MODEL,
        "resolved_model": resolved,
        "local_files_only": settings.HF_LOCAL_FILES_ONLY,
        "error": _embed_error,
    }


def _load() -> bool:
    """
    Load the FAISS index, metadata, and embedding model on first call.

    Returns True if loading succeeded, False if index files are absent.
    """
    global _index, _meta, _embed_model  # noqa: PLW0603

    # Fast path: already loaded — no lock needed.
    if _index is not None and _embed_model is not None:
        return True

    with _store_lock:
        # Re-check after acquiring the lock (double-checked locking pattern).
        if _index is not None and _embed_model is not None:
            return True

        index_path = settings.FAISS_INDEX_PATH
        meta_path = settings.FAISS_META_PATH

        if not os.path.exists(index_path):
            logger.warning(
                "FAISS index not found at {}. Topic retrieval disabled. "
                "Run 'python data/scripts/build_index.py' to build it.",
                index_path,
            )
            return False

        if not os.path.exists(meta_path):
            logger.warning(
                "FAISS metadata not found at {}. Topic retrieval disabled.",
                meta_path,
            )
            return False

        logger.info("Loading FAISS index from {}", index_path)
        import faiss
        _index = faiss.read_index(index_path)

        with open(meta_path, encoding="utf-8") as fh:
            _meta = json.load(fh)

        logger.info("Loaded {} passages from metadata.", len(_meta))

        # _load_embed_model() acquires _store_lock itself; call the inner logic
        # directly here since we already hold the lock.
        _offline_env()
        _embed_resolved_model_local = _resolve_model_ref(settings.EMBED_MODEL, "embeddings")
        global _embed_error, _embed_resolved_model  # noqa: PLW0603
        _embed_resolved_model = _embed_resolved_model_local
        if _embed_model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model: {}", _embed_resolved_model)
                _embed_model = SentenceTransformer(
                    _embed_resolved_model,
                    local_files_only=settings.HF_LOCAL_FILES_ONLY,
                )
                _embed_error = ""
                logger.info("Embedding model ready.")
            except Exception as exc:
                _embed_error = (
                    f"{exc!r}. Put the embedding model in ./models/embeddings/ or set "
                    "EMBED_MODEL to a local folder."
                )
                logger.warning("Embedding model unavailable; vector indexing disabled: {}", _embed_error)

        if _embed_model is None:
            return False

        if not _index_is_current():
            try:
                _reembed_all()
            except Exception as exc:
                logger.error("Re-indexing for the new embedding model failed: {}", exc)
                _index = None
                return False
        return True


# ──────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────
def query(topic: str, grade_level: int, k: int = 3) -> list[dict[str, Any]]:
    """
    Embed the topic string and return the top-k relevant curriculum passages.

    Args:
        topic:       Topic description to search for.
        grade_level: Student's grade level (used for metadata filtering hint).
        k:           Number of results to return.

    Returns:
        List of dicts with keys: passage, source, grade_hint, score.
        Returns [] if the index is not available.
    """
    global _index, _meta, _embed_model  # noqa: PLW0603

    if _index is None:
        success = _load()
        if not success:
            return []

    if _index is None or _meta is None or _embed_model is None:
        return []

    query_vec = encode(_embed_model, [topic], "query")

    distances, indices = _index.search(query_vec, k)

    results: list[dict] = []
    for dist, idx in zip(distances[0], indices[0]):
        if idx < 0 or idx >= len(_meta):
            continue
        passage_meta = _meta[idx]
        results.append(
            {
                "passage": passage_meta["text"],
                "source": passage_meta["source"],
                "grade_hint": passage_meta.get("grade_hint", "all"),
                "score": float(dist),
            }
        )

    logger.debug(
        "FAISS query='{}' grade={} returned {} result(s)", topic, grade_level, len(results)
    )
    return results


def ensure_embed_model() -> None:
    """Load the sentence-transformer embedding model into memory if not already loaded.
    Call once at startup so notes generation doesn't pay the 70-second cold-start cost.
    Also does a warmup inference so the JIT-compiled path is hot before the first real query.
    """
    global _embed_model  # noqa: PLW0603
    if _embed_model is None:
        _load_embed_model()
    if _embed_model is not None:
        try:
            _embed_model.encode(["warmup"], convert_to_numpy=True)
            logger.info("Embedding model warmup inference done.")
        except Exception as exc:
            logger.warning("Embedding warmup inference failed: {}", exc)
        # Load the index now, so a re-index after a model change happens at startup
        # rather than during a student's first question.
        if os.path.exists(settings.FAISS_INDEX_PATH):
            _load()


def add_passages(passages: list[dict]) -> int:
    """
    Embed and add new passages to the live FAISS index.

    Each passage dict must have: {"text": str, "source": str, "student_id": str | None}
    Persists updated index and metadata to disk.
    Returns number of passages added.
    """
    global _index, _meta, _embed_model  # noqa: PLW0603

    if not passages:
        return 0

    # Encode outside the lock — CPU-bound but read-only on the model.
    # Ensure model is loaded first (acquires lock internally).
    if _embed_model is None:
        _embed_model = _load_embed_model()
        if _embed_model is None:
            logger.warning("Skipping FAISS indexing because the embedding model is unavailable.")
            return 0

    # Load the saved index first. Without this, an upload made before any search
    # started a new empty index and saved it over the curriculum index on disk.
    if _index is None and os.path.exists(settings.FAISS_INDEX_PATH):
        _load()

    texts = [p["text"] for p in passages]
    embeddings = encode(_embed_model, texts, "passage")

    with _store_lock:
        if _index is None:
            import faiss
            dim = embeddings.shape[1]
            _index = faiss.IndexFlatL2(dim)
            _meta = []

        _index.add(embeddings)

        import uuid as _uuid
        if _meta is None:
            _meta = []
        for p in passages:
            _meta.append({
                "id": str(_uuid.uuid4()),
                "text": p["text"],
                "source": p.get("source", "upload"),
                "grade_hint": p.get("grade_hint", "all"),
                "student_id": p.get("student_id"),
            })

        import faiss as _faiss, json as _json, os as _os, tempfile as _tf
        index_dir = _os.path.dirname(settings.FAISS_INDEX_PATH) or "."
        _os.makedirs(index_dir, exist_ok=True)
        _faiss.write_index(_index, settings.FAISS_INDEX_PATH)
        with _tf.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False,
            dir=_os.path.dirname(settings.FAISS_META_PATH) or ".",
        ) as tmp:
            _json.dump(_meta, tmp, ensure_ascii=False)
            tmp_path = tmp.name
        _os.replace(tmp_path, settings.FAISS_META_PATH)
        write_index_marker()

        logger.info("add_passages: added {} passages, index total={}", len(passages), _index.ntotal)
        return len(passages)


def reset_index() -> None:
    """Drop the in-memory FAISS index so the next query reloads it from disk.

    Call this after an external rebuild of the curriculum index files so the
    server picks up the new content without a restart.
    """
    global _index, _meta  # noqa: PLW0603
    _index = None
    _meta = None
    logger.info("FAISS index reset; will reload from disk on next query.")
