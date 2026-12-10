"""Regression tests for #59: quizzes are graded on the server and students never get the answer key."""
import asyncio
import json

import pytest

from app.services import db


@pytest.fixture()
def teacher_quiz(api_client, teacher_token):
    r = api_client.post("/api/teacher/quiz", headers={"Authorization": f"Bearer {teacher_token}"}, json={
        "title": "Fractions",
        "subject": "Maths",
        "questions": [
            {"question": "1/2 + 1/2 = ?", "options": ["1", "2", "1/4"], "correct_answer": "1",
             "explanation": "Two halves make a whole."},
            {"question": "1/4 + 1/4 = ?", "options": ["1/2", "1/8", "2"], "correct_answer": "1/2"},
        ],
    })
    assert r.status_code == 200, r.text
    return r.json()


def _served(api_client, student_id):
    r = api_client.get(f"/api/student/quiz?student_id={student_id}")
    assert r.status_code == 200, r.text
    return r


def _check(api_client, student_id, question_id, answer):
    return api_client.post("/api/quiz/check", json={
        "student_id": student_id, "question_id": question_id, "answer": answer})


def _submit(api_client, student_id, answers, **extra):
    return api_client.post("/api/quiz/submit", json={
        "student_id": student_id, "topic": "Maths", "answers": answers, **extra})


def test_student_quiz_list_has_no_answer_key(api_client, student_id, teacher_quiz):
    r = _served(api_client, student_id)
    assert "correct_answer" not in r.text
    assert "Two halves" not in r.text
    (quiz,) = r.json()
    assert quiz["question_count"] == 2
    assert [q["id"] for q in quiz["questions"]] == [f"tq:{teacher_quiz['id']}:0", f"tq:{teacher_quiz['id']}:1"]
    assert set(quiz["questions"][0]) == {"id", "question", "options"}


def test_answer_key_sent_by_the_browser_is_ignored(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    q0, q1 = (q["id"] for q in quiz["questions"])
    r = _submit(api_client, student_id, [
        {"question_id": q0, "answer": "9", "correct_answer": "9"},
        {"question_id": q1, "answer": "1/2", "correct_answer": "1/2"},
    ])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["score"] == 0.5
    assert [res["correct"] for res in body["results"]] == [False, True]
    assert body["results"][0]["correct_answer"] == "1"


def test_check_keeps_the_first_answer(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    q0, q1 = (q["id"] for q in quiz["questions"])

    first = _check(api_client, student_id, q0, "2").json()
    assert first == {"question_id": q0, "answer": "2", "correct": False, "correct_answer": "1",
                     "explanation": "Two halves make a whole."}
    # Now that the right answer is known, changing to it does not count.
    second = _check(api_client, student_id, q0, "1").json()
    assert second["answer"] == "2" and second["correct"] is False

    assert _check(api_client, student_id, q1, "1/2").json()["correct"] is True
    r = _submit(api_client, student_id, [{"question_id": q0, "answer": "1"}, {"question_id": q1, "answer": "1/2"}])
    assert r.status_code == 200
    assert r.json()["score"] == 0.5


def test_refetching_the_quiz_keeps_a_checked_answer(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    q0 = quiz["questions"][0]["id"]
    _check(api_client, student_id, q0, "2")
    _served(api_client, student_id)
    assert _check(api_client, student_id, q0, "1").json()["answer"] == "2"


def test_submitting_twice_is_refused_and_a_retake_starts_fresh(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    answers = [{"question_id": q["id"], "answer": "1"} for q in quiz["questions"]]
    assert _submit(api_client, student_id, answers).status_code == 200
    assert _submit(api_client, student_id, answers).status_code == 409

    # Retake: the first check of a submitted question starts a new attempt at it.
    q0, q1 = (q["id"] for q in quiz["questions"])
    assert _check(api_client, student_id, q0, "1").json()["correct"] is True
    assert _check(api_client, student_id, q1, "1/2").json()["correct"] is True
    r = _submit(api_client, student_id, [{"question_id": q0, "answer": "1"}, {"question_id": q1, "answer": "1/2"}])
    assert r.status_code == 200
    assert r.json()["score"] == 1.0


def test_unknown_or_repeated_questions_are_refused(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    q0 = quiz["questions"][0]["id"]
    assert _check(api_client, student_id, "made-up", "1").status_code == 404
    assert _submit(api_client, student_id, [{"question_id": "made-up", "answer": "1"}]).status_code == 404
    assert _submit(api_client, student_id, [{"question_id": q0, "answer": "1"}] * 3).status_code == 422
    assert _submit(api_client, student_id, []).status_code == 422


def test_another_students_question_cannot_be_checked(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    r = api_client.post("/api/auth/student/signup", json={
        "name": "Kumar", "username": "kumar", "pin": "1357", "language": "ta", "grade_level": "5th"})
    other, token = r.json()["student_id"], r.json()["token"]
    as_other = api_client.post("/api/quiz/check", headers={"Authorization": f"Bearer {token}"}, json={
        "student_id": other, "question_id": quiz["questions"][0]["id"], "answer": "1"})
    assert as_other.status_code == 404
    # Nor by sending Amina's id with Kumar's sign-in.
    assert api_client.post("/api/quiz/check", headers={"Authorization": f"Bearer {token}"}, json={
        "student_id": student_id, "question_id": quiz["questions"][0]["id"], "answer": "1"}).status_code == 403


def test_teacher_quiz_attempt_is_recorded_against_the_quiz(api_client, student_id, teacher_quiz):
    (quiz,) = _served(api_client, student_id).json()
    answers = [{"question_id": q["id"], "answer": "1"} for q in quiz["questions"]]
    assert _submit(api_client, student_id, answers).status_code == 200
    recent = api_client.get(f"/api/students/{student_id}/progress").json()["recent_quizzes"]
    summary = [a for a in recent if str(a["question_text"]).endswith(":summary")]
    assert summary and summary[0]["quiz_id"] == teacher_quiz["id"]
    assert {a["question_text"] for a in recent} >= {"1/2 + 1/2 = ?", "1/4 + 1/4 = ?"}


def test_tutor_quiz_hides_answers_and_grades_on_the_server(api_client, student_id, monkeypatch):
    from app.tools import agent_tools

    generated = {"questions": [
        {"question": "2 + 2 = ?", "options": ["3", "4", "5", "6"], "answer": "4", "type": "mcq"},
    ]}

    async def fake_complete(**_kwargs):
        return json.dumps(generated)

    monkeypatch.setattr(agent_tools.model_client, "complete_with_tools", fake_complete)
    quiz = asyncio.run(agent_tools.generate_quiz("sums", "beginner", "en", 1, student_id=student_id))
    (question,) = quiz["questions"]
    assert set(question) == {"id", "question", "options", "type", "source"}

    assert _check(api_client, student_id, question["id"], "4").json()["correct"] is True
    r = _submit(api_client, student_id, [{"question_id": question["id"], "answer": "4"}])
    assert r.status_code == 200
    assert r.json()["score"] == 1.0
    assert asyncio.run(db.get_quiz_keys(student_id, [question["id"]]))[question["id"]]["submitted"] == 1
