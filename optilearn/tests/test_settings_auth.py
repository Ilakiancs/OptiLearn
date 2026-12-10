"""Regression tests for #54: only teachers change the network mode, only admins change API keys."""
import pytest

from app.core.config import settings
from app.services import model_client


@pytest.fixture()
def env_file(tmp_path, monkeypatch, api_client):
    """Point the settings routes at a throwaway .env and user_settings.json."""
    path = tmp_path / ".env"
    path.write_text("GEMMA_API_KEY=\nDB_PATH=./data/optilearn.db\n", encoding="utf-8")
    monkeypatch.setenv("ENV_FILE", str(path))
    monkeypatch.setattr(model_client, "_USER_SETTINGS_PATH", tmp_path / "user_settings.json")
    monkeypatch.setattr(model_client, "_runtime_network_mode", model_client._runtime_network_mode)
    for name in ("GEMMA_API_KEY", "BEY_API_KEY", "USE_LOCAL_OLLAMA"):
        monkeypatch.setattr(settings, name, getattr(settings, name))
    return path


@pytest.fixture()
def plain_teacher_token(api_client, teacher_token):
    headers = {"Authorization": f"Bearer {teacher_token}"}
    r = api_client.post("/api/auth/admin/teachers", headers=headers, json={
        "username": "mrsilva", "password": "pass1234", "display_name": "Mr Silva"})
    assert r.status_code == 200, r.text
    r = api_client.post("/api/auth/teacher/login", json={"username": "mrsilva", "password": "pass1234"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_network_mode_needs_a_teacher(api_client, env_file, plain_teacher_token):
    assert api_client.post("/api/settings/network-mode", json={"mode": "offline"}).status_code == 401
    r = api_client.post("/api/settings/network-mode", json={"mode": "offline"},
                        headers={"Authorization": f"Bearer {plain_teacher_token}"})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "offline"
    # Every device can still read the status.
    assert api_client.get("/api/settings/network-mode").status_code == 200


def test_api_keys_need_an_admin(api_client, env_file, teacher_token, plain_teacher_token):
    body = {"bey_api_key": "abc123"}
    assert api_client.post("/api/settings/api-keys", json=body).status_code == 401
    r = api_client.post("/api/settings/api-keys", json=body,
                        headers={"Authorization": f"Bearer {plain_teacher_token}"})
    assert r.status_code == 403
    assert "BEY_API_KEY" not in env_file.read_text(encoding="utf-8")

    r = api_client.post("/api/settings/api-keys", json=body,
                        headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 200, r.text
    assert "BEY_API_KEY=abc123" in env_file.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("value", ["probe\nDB_PATH=C:/elsewhere.db", "probe\rDB_PATH=x", "probe\x00"])
def test_api_key_with_line_break_is_rejected(api_client, env_file, teacher_token, value):
    before = env_file.read_text(encoding="utf-8")
    r = api_client.post("/api/settings/api-keys", json={"bey_api_key": value},
                        headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 422
    assert env_file.read_text(encoding="utf-8") == before
