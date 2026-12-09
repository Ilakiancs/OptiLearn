"""Download the offline models OptiLearn uses, for running from source.

    python scripts/download_models.py                  # everything (about 3.5 GB)
    python scripts/download_models.py --no-sinhala-voice

The Windows installer bundles these already. From source, the app loads models from the
Hugging Face cache and never downloads during a lesson, so run this once while online:
  - Whisper tiny (live class speech, any language)
  - Whisper small fine-tuned for Sinhala (SinhaSpeech, University of Moratuwa) and for
    Tamil (vasista22, IIT Madras SPRING Lab); used when the lesson language is si or ta
  - the multilingual embedding model for curriculum search
  - MMS voices for Tamil, Somali and Bengali read-aloud
  - the Sinhala read-aloud voice, exported to models/tts by export_sinhala_voice.py
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

TOKENIZER_FILES = ["*.json", "*.txt", "*.model", "sentencepiece*"]


def models() -> list[tuple[str, list[str]]]:
    from app.core.config import settings

    weights = ["*.safetensors", *TOKENIZER_FILES]
    wanted = [(settings.WHISPER_HF_MODEL, weights)]
    wanted += [(repo, [*weights, "pytorch_model.bin"]) for repo in settings.WHISPER_LANGUAGE_MODELS.values()]
    embed = settings.EMBED_MODEL if "/" in settings.EMBED_MODEL else f"sentence-transformers/{settings.EMBED_MODEL}"
    wanted.append((embed, ["model.safetensors", *TOKENIZER_FILES, "1_Pooling/*"]))
    wanted += [(repo, weights) for repo in ("facebook/mms-tts-tam", "facebook/mms-tts-som", "facebook/mms-tts-ben")]
    return wanted


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-sinhala-voice", action="store_true", help="skip exporting the Sinhala voice")
    args = ap.parse_args()

    from huggingface_hub import snapshot_download

    for repo, patterns in models():
        print(f"- {repo}", flush=True)
        snapshot_download(repo, allow_patterns=patterns)
    if not args.no_sinhala_voice:
        print("- Sinhala voice (Dialog / University of Moratuwa)", flush=True)
        subprocess.run([sys.executable, str(APP / "scripts" / "export_sinhala_voice.py")], check=True)
    print("Done. The app now works offline.")


if __name__ == "__main__":
    main()
