"""Study materials (/api/feature1) open only for their own student or a signed-in teacher.

Another student gets 403 when they name someone else's student id, and 404 when they
name their own id with someone else's material, so a guessed material id never confirms
that the material exists. Nobody signed in gets 401. Streaming routes refuse with a real
status code before any stream starts.
"""

import asyncio
import json

import pytest

from app.api.routes import feature1
from app.core.config import settings
from app.services import db

NOBODY = {"Authorization": ""}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _no_models(monkeypatch, tmp_path):
    """No real AI calls and no files outside the test folder."""

    async def fake_generate(prompt, route_type, **kwargs):
        for token in ("Plants ", "make ", "food."):
            yield token

    monkeypatch.setattr(feature1, "route_generate", fake_generate)
    monkeypatch.setattr(feature1, "route_generate_with_fallback", fake_generate)
    monkeypatch.setattr(settings, "MATERIALS_DIR", str(tmp_path / "materials"))


@pytest.fixture()
def kumar(api_client):
    r = api_client.post("/api/auth/student/signup", json={
        "name": "Kumar", "username": "kumar", "pin": "1357", "language": "en", "grade_level": "5th"})
    assert r.status_code == 200, r.text
    return {"id": r.json()["student_id"], "headers": _bearer(r.json()["token"])}


@pytest.fixture()
def teacher(teacher_token):
    return _bearer(teacher_token)


@pytest.fixture()
def material_id(api_client, student_id):
    """A translated material that belongs to Amina."""

    async def make():
        row = await db.create_material(
            title="plants.txt", subject="science", file_path="plants.txt",
            student_id=student_id, target_language="en", source_language="en",
            material_type="text", page_count=1, preview="Plants make food from sunlight.",
        )
        await db.update_material_translation(
            row["id"], "Plants make food from sunlight.", faiss_indexed=False, target_language="en")
        return row["id"]

    return asyncio.run(make())


def _events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def _assert_refused(response, status):
    """A plain JSON refusal, not a 200 stream carrying an error event."""
    assert response.status_code == status, response.text
    assert "detail" in response.json()


# ── /languages stays open ──────────────────────────────────────

def test_languages_need_no_sign_in(api_client):
    assert api_client.get("/api/feature1/languages", headers=NOBODY).status_code == 200


# ── /sessions/{student_id} ─────────────────────────────────────

def test_session_list_owner_and_teacher_allowed(api_client, student_id, material_id, teacher):
    for headers in ({}, teacher):
        r = api_client.get(f"/api/feature1/sessions/{student_id}", headers=headers)
        assert r.status_code == 200, r.text
        assert [s["material_id"] for s in r.json()["sessions"]] == [material_id]


def test_session_list_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    _assert_refused(api_client.get(f"/api/feature1/sessions/{student_id}", headers=kumar["headers"]), 403)
    _assert_refused(api_client.get(f"/api/feature1/sessions/{student_id}", headers=NOBODY), 401)


# ── /sessions/{student_id}/{material_id} ───────────────────────

def test_saved_session_owner_and_teacher_allowed(api_client, student_id, material_id, teacher):
    for headers in ({}, teacher):
        r = api_client.get(f"/api/feature1/sessions/{student_id}/{material_id}", headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["translated_text"] == "Plants make food from sunlight."


def test_saved_session_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    url = f"/api/feature1/sessions/{student_id}/{material_id}"
    _assert_refused(api_client.get(url, headers=kumar["headers"]), 403)
    _assert_refused(api_client.get(url, headers=NOBODY), 401)
    # Kumar's own id with Amina's material looks the same as a material that does not exist.
    _assert_refused(api_client.get(f"/api/feature1/sessions/{kumar['id']}/{material_id}", headers=kumar["headers"]), 404)
    _assert_refused(api_client.get(f"/api/feature1/sessions/{kumar['id']}/nope", headers=kumar["headers"]), 404)


def test_saved_session_teacher_cannot_mix_students(api_client, student_id, material_id, kumar, teacher):
    r = api_client.get(f"/api/feature1/sessions/{kumar['id']}/{material_id}", headers=teacher)
    _assert_refused(r, 404)


# ── /upload ────────────────────────────────────────────────────

def _upload(api_client, for_student, headers):
    return api_client.post("/api/feature1/upload", headers=headers, data={
        "student_id": for_student, "target_language": "en", "source_language_hint": "en",
        "text_input": "Plants make food from sunlight.",
    })


def test_upload_owner_and_teacher_allowed(api_client, student_id, teacher):
    for headers in ({}, teacher):
        r = _upload(api_client, student_id, headers)
        assert r.status_code == 200, r.text
        material = asyncio.run(db.get_material(r.json()["material_id"]))
        assert material["student_id"] == student_id


def test_upload_refuses_other_student_and_nobody(api_client, student_id, kumar, tmp_path):
    _assert_refused(_upload(api_client, student_id, kumar["headers"]), 403)
    _assert_refused(_upload(api_client, student_id, NOBODY), 401)
    assert not (tmp_path / "materials" / student_id).exists()


# ── /translate ─────────────────────────────────────────────────

def _translate(api_client, material_id, for_student, headers):
    return api_client.post("/api/feature1/translate", headers=headers, json={
        "material_id": material_id, "student_id": for_student, "target_language": "en"})


def test_translate_owner_allowed(api_client, student_id, material_id, monkeypatch):
    # A cached translation answers at once, without running the persist job.
    monkeypatch.setitem(feature1._translation_cache, f"{material_id}:en", "Plants make food.")
    r = _translate(api_client, material_id, student_id, {})
    assert r.status_code == 200, r.text
    assert _events(r)[0] == {"type": "page_complete", "page": 1, "full_text": "Plants make food."}


def test_translate_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    _assert_refused(_translate(api_client, material_id, student_id, kumar["headers"]), 403)
    _assert_refused(_translate(api_client, material_id, kumar["id"], kumar["headers"]), 404)
    _assert_refused(_translate(api_client, material_id, student_id, NOBODY), 401)


# ── /explain ───────────────────────────────────────────────────

def _explain(api_client, material_id, for_student, headers):
    return api_client.post("/api/feature1/explain", headers=headers, json={
        "material_id": material_id, "student_id": for_student, "language": "en"})


def test_explain_owner_and_teacher_allowed(api_client, student_id, material_id, teacher):
    for headers in ({}, teacher):
        r = _explain(api_client, material_id, student_id, headers)
        assert r.status_code == 200, r.text
        assert "Plants make food." in "".join(e.get("content", "") for e in _events(r))
    assert asyncio.run(db.get_material(material_id))["tutor_summary"] == "Plants make food."


def test_explain_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    _assert_refused(_explain(api_client, material_id, student_id, kumar["headers"]), 403)
    _assert_refused(_explain(api_client, material_id, kumar["id"], kumar["headers"]), 404)
    _assert_refused(_explain(api_client, material_id, student_id, NOBODY), 401)
    assert asyncio.run(db.get_material(material_id))["tutor_summary"] is None


# ── /ask ───────────────────────────────────────────────────────

def _ask(api_client, material_id, for_student, headers, fmt="stream"):
    return api_client.post("/api/feature1/ask", headers=headers, json={
        "material_id": material_id, "student_id": for_student, "question": "How do plants eat?",
        "language": "en", "format": fmt})


def test_ask_owner_allowed_and_saved(api_client, student_id, material_id):
    r = _ask(api_client, material_id, student_id, {})
    assert r.status_code == 200, r.text
    assert _events(r)[-1]["type"] == "done"
    history = json.loads(asyncio.run(db.get_material(material_id))["tutor_history"])
    assert [entry["type"] for entry in history] == ["question", "answer"]


def test_ask_teacher_allowed(api_client, student_id, material_id, teacher):
    assert _ask(api_client, material_id, student_id, teacher).status_code == 200


def test_ask_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    for fmt in ("stream", "json"):
        _assert_refused(_ask(api_client, material_id, student_id, kumar["headers"], fmt), 403)
        _assert_refused(_ask(api_client, material_id, kumar["id"], kumar["headers"], fmt), 404)
        _assert_refused(_ask(api_client, material_id, student_id, NOBODY, fmt), 401)
    assert json.loads(asyncio.run(db.get_material(material_id))["tutor_history"]) == []


# ── /materials/{material_id}/export ────────────────────────────

def _export(api_client, material_id, for_student, headers):
    return api_client.get(f"/api/feature1/materials/{material_id}/export", headers=headers,
                          params={"student_id": for_student, "target_language": "en"})


def test_export_owner_and_teacher_allowed(api_client, student_id, material_id, teacher):
    for headers in ({}, teacher):
        r = _export(api_client, material_id, student_id, headers)
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == "application/pdf"


def test_export_refuses_other_student_and_nobody(api_client, student_id, material_id, kumar):
    _assert_refused(_export(api_client, material_id, student_id, kumar["headers"]), 403)
    _assert_refused(_export(api_client, material_id, kumar["id"], kumar["headers"]), 404)
    _assert_refused(_export(api_client, material_id, student_id, NOBODY), 401)
