"""Regression tests for #60: a teacher's readable password is kept only while an admin's hand-out is current."""
import asyncio
import sqlite3

from app.core.config import settings
from app.services import db


def _teachers(api_client, token):
    r = api_client.get("/api/auth/admin/teachers", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return {t["username"]: t for t in r.json()}


def _create_mrsilva(api_client, admin_token):
    r = api_client.post("/api/auth/admin/teachers", headers={"Authorization": f"Bearer {admin_token}"}, json={
        "username": "mrsilva", "password": "pass1234", "display_name": "Mr Silva"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_admins_own_setup_password_is_not_kept(api_client, teacher_token):
    admin = _teachers(api_client, teacher_token)["msamara"]
    assert admin["initial_password"] is None
    assert admin["password_set_by_teacher"] is True


def test_handed_out_password_is_shown_until_the_teacher_changes_it(api_client, teacher_token):
    _create_mrsilva(api_client, teacher_token)
    silva = _teachers(api_client, teacher_token)["mrsilva"]
    assert silva["initial_password"] == "pass1234"
    assert silva["password_set_by_teacher"] is False

    login = api_client.post("/api/auth/teacher/login", json={"username": "mrsilva", "password": "pass1234"})
    r = api_client.post("/api/auth/teacher/change-password", headers={"Authorization": f"Bearer {login.json()['token']}"},
                        json={"current_password": "pass1234", "new_password": "newpass99", "confirm_password": "newpass99"})
    assert r.status_code == 200, r.text

    silva = _teachers(api_client, teacher_token)["mrsilva"]
    assert silva["initial_password"] is None
    assert silva["password_set_by_teacher"] is True
    assert "pass1234" not in api_client.get(
        "/api/auth/admin/teachers", headers={"Authorization": f"Bearer {teacher_token}"}).text


def test_admin_reset_hands_out_a_new_password(api_client, teacher_token):
    teacher_id = _create_mrsilva(api_client, teacher_token)
    r = api_client.post(f"/api/auth/admin/teachers/{teacher_id}/reset-password",
                        headers={"Authorization": f"Bearer {teacher_token}"}, json={"new_password": "fresh777"})
    assert r.status_code == 200, r.text
    assert _teachers(api_client, teacher_token)["mrsilva"]["initial_password"] == "fresh777"


def test_startup_clears_stale_and_self_chosen_passwords(api_client, teacher_token):
    _create_mrsilva(api_client, teacher_token)
    # A database from before the fix: the admin's own password is stored, and Mr Silva
    # changed his password but the old one is still listed.
    with sqlite3.connect(settings.DB_PATH) as conn:
        conn.execute("UPDATE teachers SET initial_password = 'secret123' WHERE username = 'msamara'")
        conn.execute("UPDATE teachers SET password_hash = 'changed' WHERE username = 'mrsilva'")
        conn.execute("INSERT INTO teachers (id, username, password_hash, original_password_hash, display_name, "
                     "initial_password, created_by, is_active) VALUES ('t3', 'msperera', 'h', 'h', 'Ms Perera', "
                     "'handout1', 'someone', 1)")
    asyncio.run(db.init_db())
    with sqlite3.connect(settings.DB_PATH) as conn:
        rows = dict(conn.execute("SELECT username, initial_password FROM teachers").fetchall())
    assert rows == {"msamara": None, "mrsilva": None, "msperera": "handout1"}
