"""Offline Sinhala read-aloud with a Dialog/UoM Sinhala VITS voice exported to ONNX.

The voice folder (models/tts/<SINHALA_VOICE>) holds:
  model.onnx   the VITS generator, exported from the published Coqui checkpoint
  voice.json   char_to_id table, blank id, sample rate and synthesis scales
It is made by scripts/export_sinhala_voice.py. Only onnxruntime is needed at run time.
"""
from __future__ import annotations

import io
import json
import threading
import wave
from pathlib import Path

from loguru import logger

from app.core.config import settings
from app.services.number_words import spell_numbers
from app.services.sinhala_romanizer import sinhala_to_roman

_lock = threading.Lock()
_loaded: tuple | None = None  # (session, meta)
_failed = False


def voice_dir() -> Path | None:
    """The installed Sinhala voice folder, or None."""
    configured = Path(settings.SINHALA_VOICE).expanduser()
    for folder in (configured, Path("models") / "tts" / settings.SINHALA_VOICE):
        if (folder / "model.onnx").is_file() and (folder / "voice.json").is_file():
            return folder
    return None


def available() -> bool:
    return voice_dir() is not None and not _failed


def _load() -> tuple | None:
    global _loaded, _failed
    if _loaded or _failed:
        return _loaded
    with _lock:
        if _loaded or _failed:
            return _loaded
        folder = voice_dir()
        if folder is None:
            return None
        try:
            import onnxruntime as ort

            meta = json.loads((folder / "voice.json").read_text(encoding="utf-8"))
            options = ort.SessionOptions()
            options.log_severity_level = 3
            session = ort.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
            _loaded = (session, meta)
            logger.info("Sinhala voice loaded from {}", folder)
        except Exception as exc:
            _failed = True
            logger.error("Sinhala voice failed to load from {}: {}", folder, exc)
    return _loaded


def text_to_ids(text: str, meta: dict) -> list[int]:
    """Sinhala text -> romanized spelling -> voice token ids, with blanks between them."""
    roman = sinhala_to_roman(spell_numbers(text, "si")).lower()
    table: dict[str, int] = meta["char_to_id"]
    ids = [table[ch] for ch in roman if ch in table]
    if meta.get("add_blank", True):
        spaced = [meta["blank_id"]] * (len(ids) * 2 + 1)
        spaced[1::2] = ids
        ids = spaced
    return ids


def synthesize(text: str) -> bytes:
    """Return a 16-bit mono WAV of the text, or b"" if the voice is not installed."""
    loaded = _load()
    if loaded is None or not text.strip():
        return b""
    session, meta = loaded
    import numpy as np

    ids = text_to_ids(text, meta)
    if len(ids) < 3:
        return b""
    feeds = {
        "input": np.array([ids], dtype=np.int64),
        "input_lengths": np.array([len(ids)], dtype=np.int64),
        "scales": np.array(
            [meta.get("noise_scale", 0.667), meta.get("length_scale", 1.0), meta.get("noise_scale_dp", 1.0)],
            dtype=np.float32,
        ),
    }
    try:
        audio = session.run(None, feeds)[0].squeeze()
    except Exception as exc:
        logger.error("Sinhala voice synthesis failed: {}", exc)
        return b""
    peak = float(np.abs(audio).max()) or 1.0
    pcm = (np.clip(audio / peak * 0.95, -1.0, 1.0) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(meta.get("sample_rate", 22050)))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()
