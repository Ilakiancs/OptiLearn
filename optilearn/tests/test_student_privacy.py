"""Regression tests for #48: student PINs and hashes must not leak to unauthenticated clients."""

SECRET_FIELDS = ("pin_visible", "password_hash")


def test_student_list_requires_teacher(api_client, student_id):
    assert api_client.get("/api/students").status_code == 401


def test_student_list_for_teacher_has_no_secrets(api_client, teacher_token, student_id):
    r = api_client.get("/api/students", headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 200
    rows = r.json()
    assert [s["id"] for s in rows] == [student_id]
    for field in SECRET_FIELDS:
        assert field not in rows[0]


def test_single_student_is_public_but_has_no_secrets(api_client, student_id):
    r = api_client.get(f"/api/students/{student_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Amina"
    assert "topic_mastery" in body
    for field in SECRET_FIELDS:
        assert field not in body


def test_student_progress_has_no_secrets(api_client, student_id):
    r = api_client.get(f"/api/students/{student_id}/progress")
    assert r.status_code == 200
    for field in SECRET_FIELDS:
        assert field not in r.json()["student"]


def test_teacher_roster_has_no_password_hash(api_client, teacher_token, student_id):
    headers = {"Authorization": f"Bearer {teacher_token}"}
    for path in ("/api/teacher/students", "/api/teacher/alerts", "/api/dashboard"):
        r = api_client.get(path, headers=headers)
        assert r.status_code == 200, path
        assert "password_hash" not in r.text, path


def test_student_can_still_sign_in_and_change_pin(api_client, student_id):
    r = api_client.post("/api/auth/student/change-pin", json={
        "student_id": student_id, "current_pin": "4821", "new_pin": "1111", "confirm_pin": "1111"})
    assert r.status_code == 200
    r = api_client.post("/api/auth/student/login", json={"username": "amina", "pin": "1111"})
    assert r.status_code == 200
