"""Running and testing from source must not depend on the developer's machine state."""
import subprocess
import sys
from pathlib import Path

from app.core.config import Settings, unknown_env_keys

ROOT = Path(__file__).resolve().parents[1]


def test_settings_from_an_older_version_do_not_stop_the_app(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# comment\nOLLAMA_MODEL=gemma4:e2b\nLATENCY_THRESHOLD_MS=200\nPORT=8123\n", encoding="utf-8")
    settings = Settings(_env_file=str(env))
    assert settings.PORT == 8123
    assert unknown_env_keys(str(env)) == ["LATENCY_THRESHOLD_MS", "OLLAMA_MODEL"]


def test_missing_env_file_has_no_unknown_keys(tmp_path):
    assert unknown_env_keys(str(tmp_path / "missing.env")) == []


def test_faiss_and_torch_can_share_a_process():
    """On macOS both bundle libomp; using both used to abort Python (OMP: Error #15)."""
    code = (
        "import app, faiss, numpy as np, torch\n"
        "i = faiss.IndexFlatL2(8); i.add(np.random.rand(50, 8).astype('float32'))\n"
        "i.search(np.random.rand(2, 8).astype('float32'), 3)\n"
        "torch.set_num_threads(2); x = torch.randn(64, 64); print(float((x @ x).sum()) == float((x @ x).sum()))\n"
    )
    env = {"PATH": "", "ENV_FILE": "/nonexistent"}  # no KMP_DUPLICATE_LIB_OK from outside
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-500:]
    assert r.stdout.strip() == "True"
