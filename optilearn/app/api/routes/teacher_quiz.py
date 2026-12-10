"""
app/api/routes/teacher_quiz.py — teacher quiz builder CRUD.

POST /api/teacher/quiz       — create a quiz
GET  /api/teacher/quiz       — list all teacher quizzes
GET  /api/teacher/quiz/{id}  — single quiz with full questions
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.routes.auth import Caller, get_caller, get_current_teacher
from app.services import db

router = APIRouter(prefix="/api/teacher/quiz", tags=["teacher-quiz"])
student_router = APIRouter(prefix="/api/student/quiz", tags=["student-quiz"])


class QuizQuestion(BaseModel):
    question: str
    options: list[str] = Field(..., min_length=2)
    correct_answer: str
    explanation: str = ""


class CreateTeacherQuizRequest(BaseModel):
    title: str = Field(..., min_length=1)
    subject: str | None = None
    questions: list[QuizQuestion] = Field(..., min_length=1)
    assigned_to: str = "all"


@router.post("")
async def create_teacher_quiz(
    body: CreateTeacherQuizRequest,
    teacher: dict = Depends(get_current_teacher),
) -> dict:
    """
    Create a teacher-authored quiz.
    assigned_to: "all" or comma-separated student IDs e.g. "id1,id2"
    """
    questions_raw = [q.model_dump() for q in body.questions]
    quiz = await db.create_teacher_quiz(
        title=body.title,
        subject=body.subject,
        questions=questions_raw,
        assigned_to=body.assigned_to,
        created_by=teacher["id"],
    )
    return quiz


@router.get("")
async def list_teacher_quizzes(
    subject: str | None = None,
    student_id: str | None = None,
    _: dict = Depends(get_current_teacher),
) -> list[dict]:
    """Return teacher quizzes. Filter by ?subject= and/or ?student_id=."""
    if subject and student_id:
        quizzes = await db.get_teacher_quizzes_by_subject(subject, student_id)
    elif student_id:
        quizzes = await db.get_teacher_quizzes_for_student(student_id)
    else:
        quizzes = await db.get_all_teacher_quizzes()
    for q in quizzes:
        q["question_count"] = len(q.get("questions", []))
    return quizzes


@router.get("/{quiz_id}")
async def get_teacher_quiz(
    quiz_id: str,
    _: dict = Depends(get_current_teacher),
) -> dict:
    """Return a single teacher quiz with full questions."""
    quiz = await db.get_teacher_quiz(quiz_id)
    if quiz is None:
        raise HTTPException(status_code=404, detail=f"Quiz '{quiz_id}' not found.")
    return quiz


@student_router.get("")
async def list_student_quizzes(
    subject: str | None = None,
    student_id: str | None = None,
    caller: Caller = Depends(get_caller),
) -> list[dict]:
    """Return quizzes assigned to a student, without their answers (#59).

    The answers are kept server-side for /api/quiz/check and /api/quiz/submit.
    """
    if not student_id:
        raise HTTPException(status_code=422, detail="student_id is required.")
    caller.require_student(student_id)
    if await db.get_student(student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    if subject:
        quizzes = await db.get_teacher_quizzes_by_subject(subject, student_id)
    else:
        quizzes = await db.get_teacher_quizzes_for_student(student_id)

    keys: list[dict] = []
    for quiz in quizzes:
        public_questions = []
        for index, q in enumerate(quiz.get("questions", [])):
            question_id = f"tq:{quiz['id']}:{index}"
            keys.append({
                "question_id": question_id,
                "quiz_id": quiz["id"],
                "question": q.get("question", ""),
                "answer": q.get("correct_answer", ""),
                "explanation": q.get("explanation", ""),
            })
            public_questions.append({
                "id": question_id,
                "question": q.get("question", ""),
                "options": q.get("options", []),
            })
        quiz["questions"] = public_questions
        quiz["question_count"] = len(public_questions)
    await db.store_quiz_keys(student_id, keys)
    return quizzes
