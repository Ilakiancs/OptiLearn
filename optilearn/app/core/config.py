"""
app/core/config.py — centralised configuration via pydantic-settings BaseSettings.

All other files import `settings` from here. No file may read os.environ directly.
"""
import os
import sys

from pydantic_settings import BaseSettings, SettingsConfigDict

_IS_WINDOWS = sys.platform == "win32"

# Desktop app passes ENV_FILE pointing to the user data dir. Web/dev mode uses
# the default .env next to the project root.
_env_file = os.environ.get("ENV_FILE", ".env")


class Settings(BaseSettings):
    """Application settings loaded from the .env file."""

    model_config = SettingsConfigDict(
        env_file=_env_file,
        env_file_encoding="utf-8",
        case_sensitive=True,
        # A setting removed in a newer version (OLLAMA_MODEL, LATENCY_THRESHOLD_MS...)
        # stays in a teacher's existing .env. Ignore it instead of refusing to start;
        # unknown_env_keys() lists them so startup can say so.
        extra="ignore",
    )

    # Model backend
    USE_LOCAL_OLLAMA: bool = True

    # Gemini API (online fallback when USE_LOCAL_OLLAMA=false and internet available)
    GEMMA_API_KEY: str = ""
    GEMINI_MODEL: str = "gemma-4-31b-it"
    GEMMA_26B_API_KEY: str = ""
    GEMMA_26B_MODEL: str = "gemma-4-31b-it"
    GEMMA_26B_BASE_URL: str = "https://generativelanguage.googleapis.com"

    # Ollama (primary — offline/local)
    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL_FAST: str = "gemma4:e2b"
    OLLAMA_MODEL_DEEP: str = "gemma4:e4b"
    OLLAMA_TUTOR_MODEL: str = "gemma4:e2b"  # FUTURE: replace with optilearn-gemma4-e2b
    # One context size for every request to the local model. Ollama reloads the model
    # (about 10 s, longer without a GPU) whenever consecutive requests ask for a
    # different num_ctx, so mixing sizes made features slow each other down.
    OLLAMA_NUM_CTX: int = 4096

    # Language detection
    LANGDETECT_CONFIDENCE_THRESHOLD: float = 0.85

    # Storage
    DB_PATH: str = "./data/optilearn.db"
    FAISS_INDEX_PATH: str = "./data/curriculum.index"
    FAISS_META_PATH: str = "./data/curriculum_meta.json"
    CURRICULUM_DIR: str = "./data/curriculum"

    # Embeddings. multilingual-e5-small was trained on Sinhala and Tamil text: a Sinhala
    # or Tamil question found the right English lesson 16 times in 20, against 10 for
    # paraphrase-multilingual-MiniLM-L12-v2 (English: 10 in 10 for both). An index built with another model is
    # re-embedded from its stored passages on startup (faiss_store._reembed_all).
    EMBED_MODEL: str = "intfloat/multilingual-e5-small"
    HF_LOCAL_FILES_ONLY: bool = True

    # Image processing
    IMAGE_MAX_PX: int = 1024

    # Materials storage
    MATERIALS_DIR: str = "./data/materials"

    # Beyond Presence (AI avatar video — online only)
    BEY_API_KEY: str = ""

    # Whisper / TTS (Phase 2–3, not used yet)
    WHISPER_BINARY: str = "./bin/whisper.exe" if _IS_WINDOWS else "./bin/whisper"
    WHISPER_MODEL: str = "./data/whisper-models/ggml-base.bin"
    WHISPER_HF_MODEL: str = "openai/whisper-tiny"
    # Whisper small models fine-tuned for one language, used whenever the teacher's
    # lesson language is one of these. Both are Apache-2.0.
    #   si: University of Moratuwa SinhaSpeech project, 15.5% WER on unseen speakers.
    #   ta: IIT Madras SPRING Lab (vasista22), trained on six public Tamil corpora.
    WHISPER_LANGUAGE_MODELS: dict[str, str] = {
        "si": "SinhaSpeech/whisper-small-sinhala-run12-best",
        "ta": "vasista22/whisper-tamil-small",
    }
    PIPER_BINARY: str = "./bin/piper.exe" if _IS_WINDOWS else "./bin/piper"
    VOICES_DIR: str = "./data/voices"
    # Sinhala read-aloud voice: a folder under models/tts (or a full path) made by
    # scripts/export_sinhala_voice.py from Dialog Axiata and the Dialog - University of
    # Moratuwa Research Lab's SinhalaVITS voices (MPL-2.0).
    SINHALA_VOICE: str = "sinhala-dialog-m1"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    FRONTEND_DIST: str = "./frontend/dist"

    # HTTPS (self-signed cert for student microphone access over LAN)
    HTTPS_PORT: int = 8443
    SSL_CERT_PATH: str = "./data/ssl/cert.pem"
    SSL_KEY_PATH: str = "./data/ssl/key.pem"


def unknown_env_keys(env_file: str | None = None) -> list[str]:
    """Settings in the .env file that this version does not use."""
    path = env_file or _env_file
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    keys = {line.split("=", 1)[0].strip() for line in lines if "=" in line and not line.lstrip().startswith("#")}
    return sorted(keys - set(Settings.model_fields))


# Singleton — import this in all other modules
settings = Settings()
