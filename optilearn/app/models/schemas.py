"""
app/models/schemas.py — Pydantic request/response schemas for all API endpoints.
"""
from pydantic import BaseModel, Field


class CreateStudentRequest(BaseModel):
    """Request body for POST /api/students."""

    name: str = Field(..., min_length=1, max_length=200)
    age: int | None = Field(default=None, ge=3, le=100)
    language: str = Field(default="en", min_length=2, max_length=10)
    grade_level: str | int = Field(default="7th")


class CreateSessionRequest(BaseModel):
    """Request body for POST /api/sessions."""

    student_id: str


class ChatRequest(BaseModel):
    """Request body for POST /api/chat."""

    student_id: str
    session_id: str
    message: str
    image_b64: str | None = None
    language: str | None = None
    model_preference: str = "fast"


class QuizAnswer(BaseModel):
    """A single quiz answer submitted by the student.

    The server grades it against its own answer key (quiz_answer_keys); a
    correct_answer sent by an older browser is ignored.
    """

    question_id: str
    answer: str


class SubmitQuizRequest(BaseModel):
    """Request body for POST /api/quiz/submit."""

    student_id: str
    session_id: str | None = None
    topic: str
    answers: list[QuizAnswer] = Field(..., min_length=1)


class CheckQuizAnswerRequest(BaseModel):
    """Request body for POST /api/quiz/check: one answer, checked as soon as it is given."""

    student_id: str
    question_id: str
    answer: str


class TeacherChatRequest(BaseModel):
    """Request body for POST /api/teacher/chat."""

    message: str
    history: list[dict] = Field(default_factory=list)
    model_preference: str = "fast"
