"""Regression tests for #58: teacher alerts are worked out from whole quizzes."""
import asyncio
import uuid

from app.services import db


def _take_quiz(api_client, student_id, correct, total=3, topic="Fractions"):
    """Save a quiz on `topic` with `correct` of `total` answers right, as /api/quiz/submit does:
    mastery first, then one row per question and one ':summary' row for the quiz."""
    score = correct / total

    async def save():
        await db.update_mastery(student_id=student_id, topic=topic, new_score=score)
        for i in range(total):
            await db.record_quiz_result(student_id=student_id, topic=topic, question_text=str(uuid.uuid4()),
                                        student_answer="x", correct=i < correct, score=1.0 if i < correct else 0.0)
        await db.record_quiz_result(student_id=student_id, topic=topic, question_text=f"quiz:{uuid.uuid4()}:summary",
                                    student_answer=str(correct), correct=correct == total, score=score)

    asyncio.run(save())


def _alerts(api_client, teacher_token):
    r = api_client.get("/api/teacher/students", headers={"Authorization": f"Bearer {teacher_token}"})
    assert r.status_code == 200, r.text
    (student,) = r.json()
    return set(student["alerts"])


def test_level_dropped_fires_when_the_last_two_quizzes_fall_a_level(api_client, teacher_token, student_id):
    for correct in (3, 3, 1, 0):  # two advanced quizzes, then two beginner ones
        _take_quiz(api_client, student_id, correct)
    assert "level_dropped" in _alerts(api_client, teacher_token)


def test_no_level_dropped_when_scores_hold_or_rise(api_client, teacher_token, student_id):
    for correct in (0, 1, 3, 3):
        _take_quiz(api_client, student_id, correct)
    assert "level_dropped" not in _alerts(api_client, teacher_token)


def test_no_level_dropped_within_one_level(api_client, teacher_token, student_id):
    for correct in (3, 3, 3, 2):  # 1.0, 1.0 then 1.0, 0.67: both pairs still advanced
        _take_quiz(api_client, student_id, correct)
    assert "level_dropped" not in _alerts(api_client, teacher_token)


def test_one_low_quiz_is_not_stuck_but_three_are(api_client, teacher_token, student_id):
    _take_quiz(api_client, student_id, 0, total=4)
    assert "stuck_on_topic" not in _alerts(api_client, teacher_token)
    _take_quiz(api_client, student_id, 1)
    _take_quiz(api_client, student_id, 0)
    assert "stuck_on_topic" in _alerts(api_client, teacher_token)
