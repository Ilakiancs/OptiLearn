"""Resolve Hugging Face model ids to their local cache folder (#53).

transformers 5 contacts huggingface.co whenever a model is loaded by Hub id, even if it
is fully cached. Offline that hangs for minutes and then fails. Loading from the cached
snapshot folder makes no network calls, so a model that was downloaded once keeps
working in a classroom with no internet.
"""
from __future__ import annotations

import glob
import os


def local_model_path(model_ref: str) -> str:
    """Return the cached snapshot folder for a Hub id, or model_ref unchanged if not cached."""
    if not model_ref or os.path.exists(os.path.expanduser(model_ref)):
        return model_ref
    # Models shipped with the Windows installer live in ./models/<group>/<name>.
    leaf = model_ref.rsplit("/", 1)[-1]
    for bundled in sorted(glob.glob(os.path.join("models", "*", leaf))):
        if os.path.isdir(bundled):
            return bundled
    from huggingface_hub import snapshot_download

    candidates = [model_ref]
    if "/" not in model_ref:
        # sentence-transformers accepts short names for its own models.
        candidates.append(f"sentence-transformers/{model_ref}")
    for repo_id in candidates:
        try:
            return snapshot_download(repo_id, local_files_only=True)
        except Exception:
            # Newer huggingface_hub refuses a snapshot that skipped any repo file (README,
            # Flax weights...), even though the model loads fine from what is there.
            folder = _cached_snapshot_folder(repo_id)
            if folder:
                return folder
    return model_ref


def _cached_snapshot_folder(repo_id: str) -> str | None:
    """The cached snapshot for repo_id's main revision, if it holds a model config."""
    try:
        from huggingface_hub import constants
    except ImportError:
        return None
    repo_dir = os.path.join(constants.HF_HUB_CACHE, "models--" + repo_id.replace("/", "--"))
    try:
        with open(os.path.join(repo_dir, "refs", "main"), encoding="utf-8") as handle:
            commit = handle.read().strip()
    except OSError:
        return None
    folder = os.path.join(repo_dir, "snapshots", commit)
    if os.path.exists(os.path.join(folder, "config.json")):
        return folder
    return None
