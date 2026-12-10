"""Build the OptiLearn Windows installer (OptiLearn-Setup-<version>.exe).

Run on Windows from any Python 3.9+, for example the dev venv:

    optilearn\\.venv\\Scripts\\python packaging\\windows\\build_installer.py --version 1.1.0

Needs: internet (first run), Node.js with pnpm or npm, and Inno Setup 6
(ISCC.exe on PATH, in the default install folder, or passed with --iscc).

What it does, into packaging/windows/build/stage (the installed app folder):
  1. Unpacks a standalone CPython 3.11 (python-build-standalone) into stage/python.
     A venv cannot be shipped: it points back at the Python of the build machine.
  2. pip installs requirements.txt (+ paddleocr --no-deps and the imgaug NumPy 2
     patch, the same steps as scripts/setup.sh) into that Python.
  3. Builds the frontend and copies the app, launcher and data files.
  4. Copies the Hugging Face models the app loads offline (Whisper, the Sinhala and
     Tamil Whisper fine-tunes as fp16, embeddings, MMS voices) into stage/models,
     exports the Sinhala voice to ONNX (scripts/export_sinhala_voice.py, cached
     after the first build) and pre-builds the curriculum search index.
  5. Smoke-tests the bundled Python, then compiles OptiLearn.iss with ISCC.

The Ollama runtime and Gemma model are not bundled (several GB); desktop.py's
first-launch screen installs and downloads them.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_SRC = HERE.parents[1]  # optilearn/
BUILD = HERE / "build"
CACHE = BUILD / "cache"
STAGE = BUILD / "stage"

PYTHON_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/20261208/"
    "cpython-3.11.18%2B20261208-x86_64-pc-windows-msvc-install_only.tar.gz"
)
PYTHON_SHA256 = "9a4d936b6e4a476bb389c05dc4b09bdc5af438dc9324fc0f780a8060d1449141"

# (Hub id, folder under stage/models, files to keep). The app finds these folders
# before trying the Hub: whisper_client._resolve_hf_asr_model, faiss_store._resolve_model_ref.
TOKENIZER_FILES = ["*.json", "*.txt", "*.model", "sentencepiece*"]
MODELS = [
    ("openai/whisper-tiny", "whisper/whisper-tiny", ["*.safetensors", *TOKENIZER_FILES]),
    ("intfloat/multilingual-e5-small", "embeddings/multilingual-e5-small",
     ["model.safetensors", *TOKENIZER_FILES, "1_Pooling/*"]),
]
# Whisper small models fine-tuned for Sinhala and Tamil (config.WHISPER_LANGUAGE_MODELS),
# saved as fp16 safetensors: about 485 MB each instead of 970 MB, same transcripts.
LANGUAGE_SPEECH = [
    ("SinhaSpeech/whisper-small-sinhala-run12-best", "whisper/whisper-small-sinhala-run12-best"),
    ("vasista22/whisper-tamil-small", "whisper/whisper-tamil-small"),
]
SPEECH_FP16 = r'''
import shutil, sys, torch
from pathlib import Path
from transformers import WhisperForConditionalGeneration
folder = Path(sys.argv[1])
tmp = folder.with_name(folder.name + ".fp16")
shutil.rmtree(tmp, ignore_errors=True)
WhisperForConditionalGeneration.from_pretrained(folder, dtype=torch.float16).save_pretrained(tmp)
for old in [*folder.glob("*.safetensors"), *folder.glob("*.bin")]:
    old.unlink()
for new in tmp.iterdir():
    shutil.move(str(new), folder / new.name)
tmp.rmdir()
'''
# MMS text-to-speech voices that work without extra tools (see tts_client.LANG_ROUTING).
VOICES = ["facebook/mms-tts-tam", "facebook/mms-tts-som", "facebook/mms-tts-ben"]
# Sinhala voice exported to ONNX by scripts/export_sinhala_voice.py (config.SINHALA_VOICE).
SINHALA_VOICE = "M1"  # clearest in testing; F2 is the clearest female voice

APP_FILES = ["desktop.py", "OptiLearn.vbs", "OptiLearn.bat", "optilearn.ico", "requirements.txt"]
APP_DIRS = ["app", "data/curriculum", "data/fonts", "data/scripts"]
# Build-time only parts of big packages; nothing imports these at runtime.
PRUNE = ["torch/include", "torch/share/cmake", "paddle/include", "cv2/include"]
PRUNE_GLOBS = ["torch/lib/*.lib", "paddle/libs/*.lib", "**/*.pdb"]

IMGAUG_PATCH = r'''
import importlib.util
from pathlib import Path
spec = importlib.util.find_spec("imgaug")
if spec is not None and spec.origin is not None:
    path = Path(spec.origin).parent / "imgaug.py"  # origin is the package __init__.py
    text = path.read_text(encoding="utf-8")
    # imgaug 0.4.0 reads np.sctypes, which NumPy 2 removed.
    fixes = {
        'set(np.sctypes["float"])': "{np.float16, np.float32, np.float64}",
        'set(np.sctypes["int"])': "{np.int8, np.int16, np.int32, np.int64}",
        'set(np.sctypes["uint"])': "{np.uint8, np.uint16, np.uint32, np.uint64}",
    }
    for old, new in fixes.items():
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("   imgaug patched for NumPy 2")
'''

SMOKE_TEST = r'''
import os, sys
sys.path.insert(0, os.getcwd())
import torch, transformers, sentence_transformers, faiss, fitz, paddleocr, webview, uvicorn
import app.main
from app.core.hf_models import local_model_path
from app.services import faiss_store, whisper_client
assert os.path.isdir(whisper_client._resolve_hf_asr_model()), "Whisper model folder not found"
assert os.path.isdir(faiss_store._resolve_model_ref(app.main.settings.EMBED_MODEL, "embeddings")), "embedding model folder not found"
if os.path.isdir(os.path.join("models", "tts")):
    assert os.path.isdir(local_model_path("facebook/mms-tts-tam")), "bundled voices not found"
assert os.path.exists(app.main.settings.FAISS_INDEX_PATH), "curriculum index not built"
# Run each bundled model once, so a missing file or a pruned dependency fails the build.
import asyncio, numpy
faiss_store.ensure_embed_model()
assert faiss_store._embed_model is not None, "embedding model did not load"
assert len(faiss_store._embed_model.encode(["hello"])[0]) > 0
asr = asyncio.run(whisper_client._get_asr_pipeline())
asr({"raw": numpy.zeros(16000, dtype=numpy.float32), "sampling_rate": 16000})
for code in app.main.settings.WHISPER_LANGUAGE_MODELS:
    path = whisper_client.language_model_path(code)
    if path:  # left out with --no-language-speech
        lang_asr = asyncio.run(whisper_client._get_language_pipeline(path))
        lang_asr({"raw": numpy.zeros(16000, dtype=numpy.float32), "sampling_rate": 16000},
                 generate_kwargs={"language": code, "task": "transcribe"})
# Sinhala and Tamil PDFs need uharfbuzz to join letters, and both fonts per page (#56).
from app.core.pdf_fonts import shaping_available
from app.api.routes.translate import _render_notes_pdf
assert shaping_available(), "uharfbuzz is missing: Sinhala and Tamil PDFs would be unreadable"
for code, text in (("si", "# ජල චක්‍රය (Water Cycle)\nලංකාව evaporation"), ("ta", "# நீர் சுழற்சி (Water Cycle)\nDNAவின் பங்கு")):
    pdf = _render_notes_pdf(title="Smoke", content_text=text, content_type="notes",
                            target_language=code, student={"name": "Smoke"}).body
    assert b"NotoSans" in pdf and pdf.startswith(b"%PDF"), f"{code} notes PDF failed"
# PaddleOCR 2.7 crashed on paddle 3.x at the first image; run its detector once.
from app.services import ocr_client
ocr_client._get_ocr("en").ocr(numpy.full((64, 256, 3), 255, dtype=numpy.uint8), cls=True)
if os.path.isdir(os.path.join("models", "tts")):
    from app.services import tts_client
    assert asyncio.run(tts_client.speak("vanakkam", "ta"))[:4] == b"RIFF", "Tamil voice did not speak"
    from app.services import sinhala_voice
    if sinhala_voice.voice_dir():
        assert sinhala_voice.synthesize("ආයුබෝවන්.")[:4] == b"RIFF", "Sinhala voice did not speak"
print("smoke test ok: python", sys.version.split()[0], "torch", torch.__version__)
'''


def step(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def run(cmd: list, **kwargs) -> None:
    print("   $", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kwargs)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch_python() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    archive = CACHE / "cpython-3.11-windows-x64.tar.gz"
    if not archive.exists() or sha256(archive) != PYTHON_SHA256:
        print("   downloading", PYTHON_URL)
        urllib.request.urlretrieve(PYTHON_URL, archive)
    if sha256(archive) != PYTHON_SHA256:
        sys.exit("Downloaded Python does not match the pinned SHA-256; refusing to continue.")
    return archive


def install_python(archive: Path) -> Path:
    target = STAGE / "python"
    if target.exists():
        shutil.rmtree(target)
    STAGE.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(STAGE, filter="data")  # the archive's top folder is python/
    python = target / "python.exe"
    if not python.exists():
        sys.exit(f"Bundled Python not found at {python}")
    return python


def install_packages(python: Path) -> None:
    pip = [python, "-m", "pip", "--disable-pip-version-check", "install", "--no-warn-script-location"]
    run([*pip, "--upgrade", "pip"])
    run([*pip, "-r", APP_SRC / "requirements.txt"])
    run([*pip, "--no-deps", "paddleocr==2.7.0.3"])


def prune(python_dir: Path) -> None:
    site = python_dir / "Lib" / "site-packages"
    freed = 0
    for rel in PRUNE:
        p = site / rel
        if p.exists():
            freed += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p)
    for pattern in PRUNE_GLOBS:
        for f in site.glob(pattern):
            freed += f.stat().st_size
            f.unlink()
    # Packages' own test suites (scipy, sympy, sklearn, numpy, ...): about 3,700 files
    # that only their developers run. Folders named "test" are left alone: some are
    # real modules. Fewer files makes the install faster.
    for tests in [p for p in site.rglob("tests") if p.is_dir()]:
        if tests.exists():
            freed += sum(f.stat().st_size for f in tests.rglob("*") if f.is_file())
            shutil.rmtree(tests)
    for cache in python_dir.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    print(f"   pruned {freed / 1e6:,.0f} MB of headers, import libraries, debug symbols and package tests")


def build_frontend() -> None:
    fe = APP_SRC / "frontend"
    pnpm, npm = shutil.which("pnpm"), shutil.which("npm")
    if pnpm:
        run([pnpm, "install", "--frozen-lockfile"], cwd=fe)
        run([pnpm, "run", "build"], cwd=fe)
    elif npm:
        run([npm, "install"], cwd=fe)
        run([npm, "run", "build"], cwd=fe)
    else:
        sys.exit("Node.js with pnpm or npm is needed to build the frontend.")


def copy_app() -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for rel in APP_DIRS:
        dst = STAGE / rel
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(APP_SRC / rel, dst, ignore=ignore)
    dist = STAGE / "frontend" / "dist"
    if dist.exists():
        shutil.rmtree(dist)
    shutil.copytree(APP_SRC / "frontend" / "dist", dist)
    for rel in APP_FILES:
        shutil.copy2(APP_SRC / rel, STAGE / rel)
    shutil.copy2(APP_SRC.parent / "LICENSE", STAGE / "LICENSE.txt")


def copy_models(python: Path, voices: bool, language_speech: bool) -> None:
    jobs = [(repo, f"models/{folder}", patterns) for repo, folder, patterns in MODELS]
    if language_speech:
        jobs += [(repo, f"models/{folder}", ["*.safetensors", "pytorch_model.bin", *TOKENIZER_FILES])
                 for repo, folder in LANGUAGE_SPEECH]
    if voices:
        jobs += [(repo, f"models/tts/{repo.split('/')[1]}", ["*.safetensors", *TOKENIZER_FILES])
                 for repo in VOICES]
    script = (
        "import sys\n"
        "from huggingface_hub import snapshot_download\n"
        "repo, dest, *patterns = sys.argv[1:]\n"
        "snapshot_download(repo, local_dir=dest, allow_patterns=patterns)\n"
    )
    for repo, rel, patterns in jobs:
        dest = STAGE / rel
        if dest.exists():
            shutil.rmtree(dest)
        print(f"   {repo} -> {rel}")
        run([python, "-c", script, repo, dest, *patterns])
        shutil.rmtree(dest / ".cache", ignore_errors=True)
        if (repo, rel.removeprefix("models/")) in LANGUAGE_SPEECH:
            run([python, "-c", SPEECH_FP16, dest])


def export_sinhala_voice(voices: bool) -> None:
    """Export the Sinhala voice once into the build cache, then copy it to the stage."""
    if not voices:
        return
    name = f"sinhala-dialog-{SINHALA_VOICE.lower()}"
    cached = CACHE / "voices" / name
    if not (cached / "model.onnx").exists():
        # Coqui TTS lives in its own environment under the cache; it is not shipped.
        run([sys.executable, APP_SRC / "scripts" / "export_sinhala_voice.py", "--voice", SINHALA_VOICE,
             "--out", CACHE / "voices", "--work", CACHE / "voice-export"])
    dest = STAGE / "models" / "tts" / name
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(cached, dest)


def build_index(python: Path) -> None:
    env = {
        **os.environ,
        "ENV_FILE": str(BUILD / "no.env"),
        "EMBED_MODEL": str(STAGE / "models" / "embeddings" / "multilingual-e5-small"),
        "HF_HUB_OFFLINE": "1",
        "PYTHONUTF8": "1",
    }
    run([python, "data/scripts/build_index.py"], cwd=STAGE, env=env)


def smoke_test(python: Path) -> None:
    env = {**os.environ, "ENV_FILE": str(BUILD / "no.env"), "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1",
           "DB_PATH": str(BUILD / "smoke.db")}
    run([python, "-c", SMOKE_TEST], cwd=STAGE, env=env)
    for leftover in ("smoke.db", "smoke.db-wal", "smoke.db-shm"):
        (BUILD / leftover).unlink(missing_ok=True)
    for cache in STAGE.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def find_iscc(explicit: str | None) -> Path:
    candidates = [explicit, shutil.which("ISCC"),
                  os.path.expandvars(r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"),
                  os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")]
    for c in candidates:
        if c and Path(c).exists():
            return Path(c)
    sys.exit("Inno Setup 6 (ISCC.exe) not found. Install it from jrsoftware.org or pass --iscc.")


def folder_size(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e9


def main() -> None:
    if sys.platform != "win32":
        sys.exit("The Windows installer must be built on Windows.")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", required=True, help="installer version, e.g. 1.1.0")
    ap.add_argument("--iscc", help="path to ISCC.exe")
    ap.add_argument("--reuse-python", action="store_true",
                    help="keep build/stage/python from the last build (skips the long pip install)")
    ap.add_argument("--no-voices", action="store_true",
                    help="leave out the MMS and Sinhala voices (about 520 MB)")
    ap.add_argument("--no-language-speech", action="store_true",
                    help="leave out the Sinhala and Tamil speech recognition models (about 970 MB)")
    ap.add_argument("--skip-frontend", action="store_true", help="use the existing frontend/dist")
    ap.add_argument("--stage-only", action="store_true", help="prepare build/stage but do not run ISCC")
    args = ap.parse_args()

    python = STAGE / "python" / "python.exe"
    if args.reuse_python and python.exists():
        step("Reusing bundled Python and packages from the last build")
    else:
        step("Bundled Python 3.11")
        python = install_python(fetch_python())
        step("Installing Python packages (takes a while the first time)")
        install_packages(python)
    prune(python.parent)  # safe to repeat
    run([python, "-c", IMGAUG_PATCH])  # safe to repeat
    if not args.skip_frontend:
        step("Building the frontend")
        build_frontend()
    step("Copying the app")
    copy_app()
    step("Copying offline models")
    copy_models(python, voices=not args.no_voices, language_speech=not args.no_language_speech)
    export_sinhala_voice(voices=not args.no_voices)
    step("Building the curriculum search index")
    build_index(python)
    step("Smoke test")
    smoke_test(python)
    print(f"   stage size: {folder_size(STAGE):.2f} GB")
    if args.stage_only:
        return
    step("Compiling the installer")
    iscc = find_iscc(args.iscc)
    run([iscc, f"/DAppVersion={args.version}", f"/DStageDir={STAGE}", HERE / "OptiLearn.iss"], cwd=HERE)
    out = HERE / "dist" / f"OptiLearn-Setup-{args.version}.exe"
    print(f"\nDone: {out} ({out.stat().st_size / 1e9:.2f} GB)")


if __name__ == "__main__":
    main()
