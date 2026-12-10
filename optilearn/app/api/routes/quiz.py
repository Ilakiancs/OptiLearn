"""
app/api/routes/quiz.py — quiz answer checking, submission and scoring.

Students never receive answer keys (#59). Every question served to a student has its
answer stored server-side in quiz_answer_keys (by generate_quiz for tutor-chat quizzes
and by GET /api/student/quiz for teacher quizzes):

  POST /api/quiz/check   — check one answer; the first answer is kept, and the correct
                           answer is returned only once the student has answered
  POST /api/quiz/submit  — grade the whole quiz from the stored keys and update mastery
"""
from fastapi import APIRouter, Depends, HTTPException

from app.api.routes.auth import Caller, get_caller

from app.models.schemas import CheckQuizAnswerRequest, SubmitQuizRequest
from app.services import db
from app.tools.agent_tools import update_progress

router = APIRouter(prefix="/api/quiz", tags=["quiz"])

_EXPIRED = "This quiz has changed. Please start it again."


def _is_correct(answer: str | None, key: str) -> bool:
    return (answer or "").strip().lower() == key.strip().lower()


@router.post("/check")
async def check_answer(body: CheckQuizAnswerRequest, caller: Caller = Depends(get_caller)) -> dict:
    """
    Check one answer and return {question_id, answer, correct, correct_answer, explanation}.

    `answer` is the answer that counts: the first one given for this question, so a
    student cannot try a wrong answer to reveal the right one and then change it.
    """
    caller.require_student(body.student_id)
    key = await db.lock_quiz_answer(body.student_id, body.question_id, body.answer)
    if key is None:
        raise HTTPException(status_code=404, detail=_EXPIRED)
    answer = key["student_answer"]
    return {
        "question_id": body.question_id,
        "answer": answer,
        "correct": _is_correct(answer, key["answer"]),
        "correct_answer": key["answer"],
        "explanation": key.get("explanation") or "",
    }


@router.post("/submit")
async def submit_quiz(body: SubmitQuizRequest, caller: Caller = Depends(get_caller)) -> dict:
    """
    Score a quiz from the server's answer keys, persist results, and update mastery.

    Returns: {score, new_level, previous_level, mastery, results}
    """
    caller.require_student(body.student_id)
    if body.session_id and await db.get_session_for_student(body.session_id, body.student_id) is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    question_ids = [a.question_id for a in body.answers]
    if len(set(question_ids)) != len(question_ids):
        raise HTTPException(status_code=422, detail="Each question can be answered once.")

    keys = await db.get_quiz_keys(body.student_id, question_ids)
    if len(keys) != len(question_ids):
        raise HTTPException(status_code=404, detail=_EXPIRED)
    # Claim the questions before recording anything, so a repeated submit cannot
    # count the same answers twice.
    if not await db.mark_quiz_keys_submitted(body.student_id, question_ids):
        raise HTTPException(status_code=409, detail="These answers were already saved.")

    graded_answers: list[dict] = []
    for submitted in body.answers:
        key = keys[submitted.question_id]
        # An answer already checked is the one that counts.
        answer = key["student_answer"] if key["student_answer"] is not None else submitted.answer
        graded_answers.append(
            {
                "question_id": submitted.question_id,
                "question": key["question"],
                "quiz_id": key.get("quiz_id"),
                "student_answer": answer,
                "correct_answer": key["answer"],
                "correct": _is_correct(answer, key["answer"]),
            }
        )

    correct_count = sum(1 for g in graded_answers if g["correct"])
    overall_score = correct_count / len(graded_answers)
    quiz_ids = {g["quiz_id"] for g in graded_answers}
    quiz_id = quiz_ids.pop() if len(quiz_ids) == 1 else None

    progress = await update_progress(
        student_id=body.student_id,
        topic=body.topic,
        score=overall_score,
        question_ids=question_ids,
    )

    results: list[dict] = []
    for graded in graded_answers:
        record = await db.record_quiz_result(
            student_id=body.student_id,
            quiz_id=graded["quiz_id"],
            session_id=body.session_id,
            topic=body.topic,
            question_text=graded["question"],
            student_answer=graded["student_answer"],
            correct=graded["correct"],
            score=1.0 if graded["correct"] else 0.0,
        )
        results.append({**graded, "record_id": record["id"]})

    await db.record_quiz_result(
        student_id=body.student_id,
        quiz_id=quiz_id,
        session_id=body.session_id,
        topic=body.topic,
        question_text=f"quiz:{quiz_id or body.session_id or body.topic}:summary",
        student_answer=str(correct_count),
        correct=correct_count == len(graded_answers),
        score=overall_score,
    )

    return {
        "score": round(overall_score, 4),
        "new_level": progress["new_level"],
        "previous_level": progress["previous_level"],
        "mastery": progress["mastery"],
        "results": results,
    }
