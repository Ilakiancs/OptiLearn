import asyncio
import os
import sys
from pathlib import Path

import pytest

# Tests use the code's defaults, never the developer's own .env (API keys, paths, or
# settings from an older version). Set before anything imports app.core.config.
os.environ["ENV_FILE"] = os.devnull

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    """FastAPI TestClient on a fresh throwaway database (no lifespan, no network)."""
    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.services import db

    monkeypatch.setattr(settings, "DB_PATH", str(tmp_path / "test.db"))
    asyncio.run(db.init_db())

    from app.main import app

    return TestClient(app)


@pytest.fixture()
def teacher_token(api_client):
    r = api_client.post("/api/auth/setup", json={
        "username": "msamara", "password": "secret123", "display_name": "Ms Amara"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture()
def student_id(api_client):
    r = api_client.post("/api/auth/student/signup", json={
        "name": "Amina", "username": "amina", "pin": "4821", "language": "si", "grade_level": "5th"})
    assert r.status_code == 200, r.text
    return r.json()["student_id"]
