"""Personal translate & learn sessions: only the student who owns them (or a teacher) may use them."""
import sqlite3

import pytest

from app.api.routes import translate
from app.core.config import settings

NOBODY = {"Authorization": ""}


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def kumar(api_client):
    r = api_client.post("/api/auth/student/signup", headers=NOBODY, json={
        "name": "Kumar", "username": "kumar", "pin": "1357", "language": "en", "grade_level": "5th"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
def _no_models(monkeypatch):
    """Keep every test away from the real AI models."""
    async def fake_translate(text, target_language, grade, age):
        return f"[{target_language}] {text}", False

    async def fake_generate_notes(*args, **kwargs):
        return None

    monkeypatch.setattr(translate, "_translate_text", fake_translate)
    monkeypatch.setattr(translate, "_generate_notes", fake_generate_notes)


@pytest.fixture()
def session_id(api_client, student_id):
    """Amina's personal session, with a transcript and notes already saved."""
    r = api_client.post("/api/translate/start", json={"student_id": student_id, "target_language": "si"})
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]
    with sqlite3.connect(settings.DB_PATH) as conn:
        conn.execute(
            "UPDATE class_notes SET raw_transcript = ?, notes_text = ? WHERE id = ?",
            ("Plants make food from sunlight.", "Plants make food from sunlight.", sid),
        )
    return sid


def _end_body(session_id: str, student_id: str) -> dict:
    return {"session_id": session_id, "student_id": student_id, "target_language": "si",
            "translated_chunks": [{"index": 0, "original": "Hello", "translated": "Hello"}]}


# ── /start ──────────────────────────────────────────────────────────────

def test_start_owner_teacher_other_nobody(api_client, student_id, kumar, teacher_token):
    body = {"student_id": student_id, "target_language": "si"}
    assert api_client.post("/api/translate/start", json=body).status_code == 200
    assert api_client.post("/api/translate/start", json=body, headers=_bearer(teacher_token)).status_code == 200
    r = api_client.post("/api/translate/start", json=body, headers=_bearer(kumar["token"]))
    assert r.status_code == 403
    assert r.json()["detail"] == "You can only open your own work."
    r = api_client.post("/api/translate/start", json=body, headers=NOBODY)
    assert r.status_code == 401


# ── /sessions/{student_id} ──────────────────────────────────────────────

def test_sessions_list_access(api_client, student_id, session_id, kumar, teacher_token):
    url = f"/api/translate/sessions/{student_id}"
    r = api_client.get(url)
    assert r.status_code == 200
    assert [s["id"] for s in r.json()] == [session_id]
    assert api_client.get(url, headers=_bearer(teacher_token)).status_code == 200
    assert api_client.get(url, headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.get(url, headers=NOBODY).status_code == 401


# ── GET /{session_id} ───────────────────────────────────────────────────

def test_get_session_access(api_client, student_id, session_id, kumar, teacher_token):
    url = f"/api/translate/{session_id}"
    r = api_client.get(url)
    assert r.status_code == 200
    assert r.json()["student_id"] == student_id
    assert api_client.get(url, headers=_bearer(teacher_token)).status_code == 200
    assert api_client.get(url, headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.get(url, headers=NOBODY).status_code == 401


def test_unknown_session_is_404(api_client, student_id):
    r = api_client.get("/api/translate/does-not-exist")
    assert r.status_code == 404
    assert r.json()["detail"] == "Session not found."


# ── GET /{session_id}/notes (SSE) ───────────────────────────────────────

def test_notes_stream_access(api_client, student_id, session_id, kumar, teacher_token):
    url = f"/api/translate/{session_id}/notes"
    r = api_client.get(url)
    assert r.status_code == 200
    assert '"type": "done"' in r.text
    assert api_client.get(url, headers=_bearer(teacher_token)).status_code == 200
    # Refused with a real status before any stream starts.
    r = api_client.get(url, headers=_bearer(kumar["token"]))
    assert r.status_code == 403
    assert "text/event-stream" not in r.headers.get("content-type", "")
    assert api_client.get(url, headers=NOBODY).status_code == 401
    assert api_client.get("/api/translate/nope/notes").status_code == 404


# ── /end ────────────────────────────────────────────────────────────────

def test_end_access(api_client, student_id, session_id, kumar, teacher_token):
    r = api_client.post("/api/translate/end", json=_end_body(session_id, student_id))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "generating"
    r = api_client.post("/api/translate/end", json=_end_body(session_id, student_id),
                        headers=_bearer(teacher_token))
    assert r.status_code == 200, r.text
    r = api_client.post("/api/translate/end", json=_end_body(session_id, student_id),
                        headers=_bearer(kumar["token"]))
    assert r.status_code == 403
    r = api_client.post("/api/translate/end", json=_end_body(session_id, student_id), headers=NOBODY)
    assert r.status_code == 401


def test_end_refuses_own_id_on_someone_elses_session(api_client, student_id, session_id, kumar):
    """Kumar sends his own id with Amina's session: refused, and her transcript is untouched."""
    r = api_client.post("/api/translate/end", json=_end_body(session_id, kumar["student_id"]),
                        headers=_bearer(kumar["token"]))
    assert r.status_code == 403
    with sqlite3.connect(settings.DB_PATH) as conn:
        transcript = conn.execute(
            "SELECT raw_transcript FROM class_notes WHERE id = ?", (session_id,)).fetchone()[0]
    assert transcript == "Plants make food from sunlight."


def test_end_teacher_cannot_mix_session_and_student(api_client, student_id, session_id, kumar, teacher_token):
    r = api_client.post("/api/translate/end", json=_end_body(session_id, kumar["student_id"]),
                        headers=_bearer(teacher_token))
    assert r.status_code == 403


# ── /export-notes ───────────────────────────────────────────────────────

def test_export_notes_access(api_client, student_id, session_id, kumar, teacher_token):
    body = {"session_id": session_id, "export_type": "notes"}
    r = api_client.post("/api/translate/export-notes", json=body)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert api_client.post("/api/translate/export-notes", json=body,
                           headers=_bearer(teacher_token)).status_code == 200
    assert api_client.post("/api/translate/export-notes", json=body,
                           headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.post("/api/translate/export-notes", json=body, headers=NOBODY).status_code == 401
    r = api_client.post("/api/translate/export-notes", json={"session_id": "nope"})
    assert r.status_code == 404


# ── /text-chunk, /chunk, /finalize ──────────────────────────────────────

def test_text_chunk_access(api_client, student_id, session_id, kumar, teacher_token):
    def body(sid_student):
        return {"session_id": session_id, "student_id": sid_student, "target_language": "si",
                "index": 0, "original": "Hello"}

    r = api_client.post("/api/translate/text-chunk", json=body(student_id))
    assert r.status_code == 200, r.text
    assert r.json()["translated"] == "[si] Hello"
    assert api_client.post("/api/translate/text-chunk", json=body(student_id),
                           headers=_bearer(teacher_token)).status_code == 200
    assert api_client.post("/api/translate/text-chunk", json=body(student_id),
                           headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.post("/api/translate/text-chunk", json=body(kumar["student_id"]),
                           headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.post("/api/translate/text-chunk", json=body(student_id),
                           headers=NOBODY).status_code == 401


def test_audio_chunk_access(api_client, student_id, session_id, kumar, teacher_token):
    def send(headers=None, sid=session_id):
        return api_client.post(
            "/api/translate/chunk",
            files={"audio": ("chunk.wav", b"\0" * 10, "audio/wav")},
            data={"session_id": sid, "target_language": "si", "chunk_index": "0"},
            headers=headers,
        )

    r = send()
    assert r.status_code == 200
    assert '"type": "skip"' in r.text  # too short to transcribe: no model call
    assert send(_bearer(teacher_token)).status_code == 200
    assert send(_bearer(kumar["token"])).status_code == 403
    assert send(NOBODY).status_code == 401
    assert send(sid="nope").status_code == 404


def test_finalize_access(api_client, student_id, session_id, kumar, teacher_token):
    def body(sid_student):
        return {"session_id": session_id, "student_id": sid_student, "target_language": "si"}

    r = api_client.post("/api/translate/finalize", json=body(student_id))
    assert r.status_code == 200
    assert "No transcript was captured." in r.text  # no chunks saved: stops before any model call
    assert api_client.post("/api/translate/finalize", json=body(student_id),
                           headers=_bearer(teacher_token)).status_code == 200
    assert api_client.post("/api/translate/finalize", json=body(student_id),
                           headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.post("/api/translate/finalize", json=body(kumar["student_id"]),
                           headers=_bearer(kumar["token"])).status_code == 403
    assert api_client.post("/api/translate/finalize", json=body(student_id),
                           headers=NOBODY).status_code == 401
    r = api_client.post("/api/translate/finalize",
                        json={"session_id": "nope", "student_id": student_id, "target_language": "si"})
    assert r.status_code == 404


# ── open routes ─────────────────────────────────────────────────────────

def test_status_stays_open(api_client):
    assert api_client.get("/api/translate/status", headers=NOBODY).status_code == 200
