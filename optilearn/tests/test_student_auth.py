"""Students sign in with a token; only they (or a teacher) can open their work."""
import pytest

NOBODY = {"Authorization": ""}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _signup(api_client, username, pin="1357"):
    r = api_client.post("/api/auth/student/signup", headers=NOBODY, json={
        "name": username.title(), "username": username, "pin": pin, "language": "en", "grade_level": "5th"})
    assert r.status_code == 200, r.text
    return r.json()


def _login(api_client, username, pin):
    return api_client.post("/api/auth/student/login", headers=NOBODY, json={"username": username, "pin": pin})


def test_sign_in_gives_a_token_for_this_student_only(api_client, student_id, teacher_token):
    kumar = _signup(api_client, "kumar")
    amina = _login(api_client, "amina", "4821").json()
    assert amina["student_id"] == student_id and amina["token"]
    url = f"/api/students/{student_id}/progress"
    assert api_client.get(url, headers=_bearer(amina["token"])).status_code == 200
    assert api_client.get(url, headers=_bearer(teacher_token)).status_code == 200
    assert api_client.get(url, headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.get(url, headers=NOBODY).status_code == 401
    assert api_client.get(url, headers=_bearer("made-up")).status_code == 401


def test_student_can_only_chat_in_their_own_session(api_client, student_id):
    kumar = _signup(api_client, "kumar")
    session = api_client.post("/api/sessions", json={"student_id": student_id}).json()
    r = api_client.post("/api/chat", headers=_bearer(kumar["token"]), json={
        "student_id": kumar["student_id"], "session_id": session["id"], "message": "hi"})
    assert r.status_code == 404
    assert api_client.get(f"/api/sessions/{session['id']}/messages", headers=_bearer(kumar["token"]),
                          params={"student_id": student_id}).status_code == 403


def test_wrong_pins_lock_the_account_for_a_while(api_client, student_id):
    for _ in range(5):
        assert _login(api_client, "amina", "0000").status_code == 401
    locked = _login(api_client, "amina", "4821")
    assert locked.status_code == 429 and int(locked.headers["Retry-After"]) > 0
    # The shared sign-in form tries teacher sign-in first; that must say "wait" too.
    teacher_try = api_client.post("/api/auth/teacher/login", headers=NOBODY, json={"username": "amina", "password": "4821"})
    assert teacher_try.status_code == 429


def test_teacher_sign_in_attempt_does_not_count_against_a_student(api_client, student_id):
    for _ in range(10):
        api_client.post("/api/auth/teacher/login", headers=NOBODY, json={"username": "amina", "password": "4821"})
    assert _login(api_client, "amina", "4821").status_code == 200


def test_one_pin_cannot_be_tried_on_every_username(api_client):
    from app.api.routes import auth
    for i in range(auth._device_throttle.free_tries):
        _login(api_client, f"nobody{i}", "1234")
    assert _login(api_client, "someone", "1234").status_code == 429


def test_pin_reset_signs_the_student_out_everywhere(api_client, student_id, teacher_token):
    token = _login(api_client, "amina", "4821").json()["token"]
    r = api_client.post(f"/api/auth/admin/students/{student_id}/reset-pin",
                        headers=_bearer(teacher_token), json={"new_pin": "9999"})
    assert r.status_code == 200
    assert api_client.get(f"/api/students/{student_id}", headers=_bearer(token)).status_code == 401


def test_pin_change_keeps_this_device_and_signs_out_others(api_client, student_id):
    here = api_client.headers["Authorization"]
    elsewhere = _login(api_client, "amina", "4821").json()["token"]
    r = api_client.post("/api/auth/student/change-pin", json={
        "student_id": student_id, "current_pin": "4821", "new_pin": "2468", "confirm_pin": "2468"})
    assert r.status_code == 200, r.text
    assert api_client.get(f"/api/students/{student_id}", headers={"Authorization": here}).status_code == 200
    assert api_client.get(f"/api/students/{student_id}", headers=_bearer(elsewhere)).status_code == 401


def test_another_student_cannot_change_my_pin(api_client, student_id):
    kumar = _signup(api_client, "kumar")
    r = api_client.post("/api/auth/student/change-pin", headers=_bearer(kumar["token"]), json={
        "student_id": student_id, "current_pin": "4821", "new_pin": "2468", "confirm_pin": "2468"})
    assert r.status_code == 403


def test_sign_out_ends_the_token(api_client, student_id):
    assert api_client.post("/api/auth/student/logout").status_code == 200
    assert api_client.get(f"/api/students/{student_id}").status_code == 401


def test_only_teachers_create_students_without_a_sign_in(api_client, student_id):
    r = api_client.post("/api/students", json={"name": "X", "age": 10, "language": "en", "grade_level": "5th"})
    assert r.status_code == 401


def test_persona_link_needs_a_sign_in(api_client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "BEY_API_KEY", "key")
    assert api_client.post("/api/persona/call", headers=NOBODY, json={"persona_id": "x"}).status_code == 401


@pytest.fixture()
def amina_archive(api_client, student_id, teacher_token):
    r = api_client.get(f"/api/students/{student_id}/export", headers=_bearer(teacher_token), params={"pin": "4821"})
    assert r.status_code == 200, r.text
    return r.content


def _import(api_client, archive, headers, **form):
    return api_client.post("/api/students/import", headers=headers,
                           files={"file": ("amina.optistudent.zip", archive, "application/zip")},
                           data={"pin": "4821", **form})


def test_archive_cannot_replace_a_student_already_here(api_client, student_id, amina_archive):
    r = _import(api_client, amina_archive, NOBODY)
    assert r.status_code == 400 and "already on this device" in r.json()["detail"]


def test_only_a_teacher_imports_into_a_chosen_student(api_client, student_id, amina_archive, teacher_token):
    kumar = _signup(api_client, "kumar")
    assert _import(api_client, amina_archive, NOBODY, target_student_id=kumar["student_id"]).status_code == 403
    assert _import(api_client, amina_archive, _bearer(teacher_token)).status_code == 200


def test_new_student_archive_still_imports_from_sign_up(api_client, student_id, amina_archive, teacher_token):
    deleted = api_client.delete(f"/api/students/{student_id}", headers=_bearer(teacher_token))
    assert deleted.status_code == 200
    r = _import(api_client, amina_archive, NOBODY)
    assert r.status_code == 200, r.text
    assert _login(api_client, "amina", "4821").status_code == 200
