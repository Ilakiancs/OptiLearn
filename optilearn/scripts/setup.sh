#!/usr/bin/env bash
# scripts/setup.sh — one-shot installer for OptiLearn
set -euo pipefail
export PYTHONUTF8=1  # Windows consoles default to cp1252, which cannot print the check marks below

echo "═══════════════════════════════════════"
echo "  OptiLearn Setup"
echo "═══════════════════════════════════════"

# ──────────────────────────────────────────
# 1. Check Python 3.11+
# ──────────────────────────────────────────
echo ""
echo "▶ Checking Python version..."
PYTHON=""
# On Windows (Git Bash) python3 is often the Microsoft Store stub and python may be
# a newer, unsupported version, so prefer the py launcher; keep the first that runs.
for candidate in "py -3.11" "py -3.12" python3 python py; do
    if $candidate -c "import sys" &>/dev/null; then
        PYTHON="$candidate"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "ERROR: Python not found. Please install Python 3.11 or higher."
    exit 1
fi

PYTHON_VERSION=$($PYTHON -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_MAJOR=$($PYTHON -c "import sys; print(sys.version_info.major)")
PYTHON_MINOR=$($PYTHON -c "import sys; print(sys.version_info.minor)")

if [ "$PYTHON_MAJOR" -lt 3 ] || { [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 11 ]; }; then
    echo "ERROR: Python 3.11+ required. Found Python $PYTHON_VERSION."
    echo "       Download from https://www.python.org/downloads/"
    exit 1
fi

echo "  ✓ Python $PYTHON_VERSION"

# ──────────────────────────────────────────
# 2. Create and activate .venv
# ──────────────────────────────────────────
echo ""
echo "▶ Creating virtual environment..."
$PYTHON -m venv .venv
# shellcheck disable=SC1091
if [ -f .venv/bin/activate ]; then
    source .venv/bin/activate
else
    source .venv/Scripts/activate  # Windows venv layout
fi
PYTHON="python"  # from here on, use the venv's interpreter
echo "  ✓ .venv created and activated"

# ──────────────────────────────────────────
# 3. Install dependencies
# ──────────────────────────────────────────
echo ""
echo "▶ Installing dependencies (this may take a few minutes)..."
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt
python -m pip install --no-deps paddleocr==2.7.0.3
python - <<'PY'
import importlib.util
from pathlib import Path

spec = importlib.util.find_spec("imgaug")
if spec is not None and spec.origin is not None:
    path = Path(spec.origin)
    text = path.read_text(encoding="utf-8")
    old = '''if NP_VERSION < 2:
    NP_FLOAT_TYPES = set(np.sctypes["float"])
    NP_INT_TYPES = set(np.sctypes["int"])
    NP_UINT_TYPES = set(np.sctypes["uint"])
else:
    NP_FLOAT_TYPES = {np.float16, np.float32, np.float64}
    NP_INT_TYPES = {np.int8, np.int16, np.int32, np.int64}
    NP_UINT_TYPES = {np.uint8, np.uint16, np.uint32, np.uint64}'''
    new = '''NP_FLOAT_TYPES = {np.float16, np.float32, np.float64}
NP_INT_TYPES = {np.int8, np.int16, np.int32, np.int64}
NP_UINT_TYPES = {np.uint8, np.uint16, np.uint32, np.uint64}'''
    if old in text:
        path.write_text(text.replace(old, new), encoding="utf-8")
PY
echo "  ✓ Dependencies installed"

# ──────────────────────────────────────────
# 4. Copy .env.example → .env if not present
# ──────────────────────────────────────────
echo ""
echo "▶ Setting up environment file..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "  ✓ .env created from .env.example"
    echo "  ⚠ Remember to add your GEMMA_API_KEY to .env"
else
    echo "  ✓ .env already exists — skipping"
fi

# ──────────────────────────────────────────
# 5. Initialise SQLite schema
# ──────────────────────────────────────────
echo ""
echo "▶ Initialising database..."
"$PYTHON" -c "
import asyncio
import sys
sys.path.insert(0, '.')
from app.services.db import init_db
asyncio.run(init_db())
print('  ✓ Database schema created')
"

# ──────────────────────────────────────────
# 6. Check curriculum directory
# ──────────────────────────────────────────
echo ""
echo "▶ Checking curriculum files..."
CURRICULUM_DIR="./data/curriculum"
TXT_COUNT=$(find "$CURRICULUM_DIR" -name "*.txt" 2>/dev/null | wc -l | tr -d ' ')

if [ "$TXT_COUNT" -eq 0 ]; then
    echo "  ⚠ WARNING: No .txt files found in $CURRICULUM_DIR"
    echo "    Add curriculum files before building the FAISS index."
    echo "    The server will start but topic retrieval will return empty results."
else
    echo "  ✓ Found $TXT_COUNT curriculum file(s)"
fi

# ──────────────────────────────────────────
# 7. Build FAISS index (skip if already exists)
# ──────────────────────────────────────────
echo ""
echo "▶ Building FAISS index..."
FAISS_INDEX="./data/curriculum.index"

if [ -f "$FAISS_INDEX" ]; then
    echo "  ✓ FAISS index already exists — skipping rebuild"
    echo "    (Delete $FAISS_INDEX and re-run setup.sh to rebuild)"
elif [ "$TXT_COUNT" -eq 0 ]; then
    echo "  ⚠ Skipping FAISS build — no curriculum files found"
else
    "$PYTHON" data/scripts/build_index.py
    echo "  ✓ FAISS index built"
fi

# ──────────────────────────────────────────
# Done
# ──────────────────────────────────────────
echo ""
echo "═══════════════════════════════════════"
echo "  Setup complete. Edit .env with your"
echo "  GEMMA_API_KEY, then run ./scripts/start.sh"
echo "═══════════════════════════════════════"
