"""New students are not flagged straight away, and Sri Lankan languages come first."""

import sqlite3
from datetime import datetime, timedelta

from app.core.config import settings


def _alerts(api_client, teacher_token, student_id):
    r = api_client.get("/api/teacher/students", headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 200, r.text
    return next(s for s in r.json() if s["id"] == student_id)["alerts"]


def _add_student(api_client, teacher_token):
    """A student added by the teacher, who has never signed in."""
    r = api_client.post("/api/students", json={"name": "Nimal", "age": 10, "language": "si", "grade_level": "5th"},
                        headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_new_student_is_not_flagged_inactive(api_client, teacher_token):
    student_id = _add_student(api_client, teacher_token)
    assert "inactive_3_days" not in _alerts(api_client, teacher_token, student_id)


def test_student_never_seen_is_flagged_3_days_after_being_added(api_client, teacher_token):
    student_id = _add_student(api_client, teacher_token)
    five_days_ago = (datetime.utcnow() - timedelta(days=5)).isoformat()
    with sqlite3.connect(settings.DB_PATH) as conn:
        conn.execute("UPDATE students SET created_at = ? WHERE id = ?", (five_days_ago, student_id))
    assert "inactive_3_days" in _alerts(api_client, teacher_token, student_id)


def test_language_list_puts_common_languages_first(api_client):
    r = api_client.get("/api/feature1/languages")
    assert r.status_code == 200
    langs = r.json()
    assert [lang["code"] for lang in langs[:5]] == ["si", "ta", "ar", "hi", "te"]
    assert all(lang["group"] == "common" for lang in langs[:5])

    rest = langs[5:]
    assert all(lang["group"] == "other" for lang in rest)
    names = [lang["name"].lower() for lang in rest]
    assert names == sorted(names)
    codes = [lang["code"] for lang in langs]
    assert len(codes) == len(set(codes))
