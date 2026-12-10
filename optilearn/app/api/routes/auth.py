"""
app/api/routes/auth.py — Offline authentication for teachers and students.

Teachers sign in with username + password, students with username + PIN. Both get a
random Bearer token (teacher_sessions: 8 hours, student_sessions: 30 days). The PIN
stays visible to admin teachers so they can help students who forget it.

Setup flow: /api/auth/setup-required → /api/auth/setup (first admin creation)
Teacher flow: POST /api/auth/teacher/login → {token, ...}
Student flow: POST /api/auth/student/login → {student_id, token, ...}

Routes that read or change one student's work depend on get_caller and call
Caller.require_student(student_id): that student, or any signed-in teacher.
"""
from __future__ import annotations

import math
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import bcrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.core.grades import VALID_GRADE_LEVELS
from app.services import db

router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_HOURS = 8
STUDENT_SESSION_DAYS = 30
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]{1,30}[a-zA-Z0-9_]$")


class TeacherLoginRequest(BaseModel):
    username: str
    password: str


class TeacherPasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str


class TeacherCreateRequest(BaseModel):
    username: str
    password: str
    display_name: str
    is_admin: bool = False


class TeacherUpdateRequest(BaseModel):
    display_name: str | None = None
    is_admin: bool | None = None


class TeacherResetPasswordRequest(BaseModel):
    new_password: str


class StudentSignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    username: str
    pin: str
    language: str = Field(default="en", min_length=2, max_length=10)
    grade_level: str


class StudentLoginRequest(BaseModel):
    username: str
    pin: str


class StudentResetPinRequest(BaseModel):
    new_pin: str


class StudentChangePinRequest(BaseModel):
    student_id: str
    current_pin: str
    new_pin: str
    confirm_pin: str


class StudentAdminCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    username: str
    pin: str
    language: str = Field(default="en", min_length=2, max_length=10)
    grade_level: str


class SetupRequest(BaseModel):
    username: str
    password: str
    display_name: str
    email: str = ""


def _clean_username(username: str) -> str:
    return username.strip().lower()


def _validate_username(username: str) -> str:
    clean = _clean_username(username)
    if not _USERNAME_RE.match(clean):
        raise HTTPException(
            status_code=422,
            detail="Use 3-32 letters, numbers, dots, dashes, or underscores.",
        )
    return clean


def _validate_password(password: str) -> None:
    if len(password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters.")


def _validate_pin(pin: str) -> None:
    if not re.fullmatch(r"\d{4}", pin or ""):
        raise HTTPException(status_code=422, detail="PIN must be exactly 4 numbers.")


def _hash_secret(secret: str) -> str:
    return bcrypt.hashpw(secret.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_secret(secret: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(secret.encode("utf-8"), hashed.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing auth token.")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth token.")
    return token.strip()


async def _teacher_from_token(token: str) -> dict:
    teacher = await db.get_teacher_by_session(token)
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    return teacher


async def get_current_teacher(authorization: str | None = Header(default=None, alias="Authorization")) -> dict:
    """FastAPI dependency that validates a teacher Bearer token."""
    return await _teacher_from_token(_bearer_token(authorization))


async def get_current_admin(teacher: dict = Depends(get_current_teacher)) -> dict:
    if int(teacher.get("is_admin") or 0) != 1:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    return teacher


@dataclass(frozen=True)
class Caller:
    """Who sent a request: a signed-in teacher, a signed-in student, or nobody."""

    teacher: dict | None = None
    student_id: str | None = None

    def require_student(self, student_id: str | None) -> None:
        """Allow the student themselves or any teacher; refuse everyone else."""
        if self.teacher is not None:
            return
        if self.student_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in again.")
        if not student_id or student_id != self.student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only open your own work.")


async def get_caller(authorization: str | None = Header(default=None, alias="Authorization")) -> Caller:
    """FastAPI dependency: resolve the Bearer token to a teacher or a student, if any."""
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return Caller()
    teacher = await db.get_teacher_by_session(token)
    if teacher is not None:
        return Caller(teacher=teacher)
    return Caller(student_id=await db.get_student_id_by_session(token))


async def require_own_student(student_id: str, caller: Caller = Depends(get_caller)) -> str:
    """Dependency for routes with student_id in the path or query."""
    caller.require_student(student_id)
    return student_id


class _LoginThrottle:
    """Slows down PIN and password guessing.

    A PIN has only 10,000 values, so without a limit a script on the classroom network
    could try them all in minutes. After `free_tries` wrong tries a key is locked for
    30 seconds, doubling with every further wrong try up to 15 minutes. State is in
    memory: a restart clears it, which is fine for a single classroom server.
    """

    BASE_LOCK_SECONDS = 30
    MAX_LOCK_SECONDS = 15 * 60
    MAX_KEYS = 10_000

    def __init__(self, free_tries: int) -> None:
        self.free_tries = free_tries
        self._failures: dict[str, tuple[int, float]] = {}

    def check(self, key: str) -> None:
        _, locked_until = self._failures.get(key, (0, 0.0))
        wait = locked_until - time.monotonic()
        if wait > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many wrong tries. Please wait a few minutes and try again.",
                headers={"Retry-After": str(math.ceil(wait))},
            )

    def failed(self, key: str) -> None:
        now = time.monotonic()
        if len(self._failures) >= self.MAX_KEYS:
            self._failures = {k: v for k, v in self._failures.items() if v[1] > now}
        count = self._failures.get(key, (0, 0.0))[0] + 1
        locked_until = 0.0
        if count >= self.free_tries:
            extra = count - self.free_tries
            locked_until = now + min(self.BASE_LOCK_SECONDS * 2 ** min(extra, 10), self.MAX_LOCK_SECONDS)
        self._failures[key] = (count, locked_until)

    def succeeded(self, key: str) -> None:
        self._failures.pop(key, None)

    def reset(self) -> None:
        self._failures.clear()


# Per account: 5 wrong tries. Per device: 30, so one PIN can't be tried on every username.
_account_throttle = _LoginThrottle(free_tries=5)
_device_throttle = _LoginThrottle(free_tries=30)


def _client_key(request: Request) -> str:
    return f"ip:{request.client.host if request.client else 'unknown'}"


def _check_throttle(request: Request, username: str) -> tuple[str, str]:
    account, device = f"user:{_clean_username(username)}", _client_key(request)
    _account_throttle.check(account)
    _device_throttle.check(device)
    return account, device


async def _create_student_session(student_id: str) -> str:
    token = secrets.token_hex(32)
    await db.create_student_session(token, student_id, datetime.utcnow() + timedelta(days=STUDENT_SESSION_DAYS))
    return token


async def _username_available_for_student(username: str) -> bool:
    teachers = await db.list_teachers(include_inactive=True)
    return (
        await db.student_username_available(username)
        and not any((t.get("username") or "").lower() == username.lower() for t in teachers)
    )


async def _username_available_for_teacher(username: str) -> bool:
    teachers = await db.list_teachers(include_inactive=True)
    return (
        not any((t.get("username") or "").lower() == username.lower() for t in teachers)
        and await db.get_student_by_username(username) is None
    )


async def _create_login_session(teacher: dict) -> dict:
    token = secrets.token_hex(32)
    expires_at = datetime.utcnow() + timedelta(hours=SESSION_HOURS)
    await db.create_teacher_session(token, teacher["id"], expires_at)
    await db.set_teacher_last_login(teacher["id"])
    return {
        "token": token,
        "teacher_id": teacher["id"],
        "display_name": teacher.get("display_name") or teacher.get("username"),
        "is_admin": bool(teacher.get("is_admin")),
        "username": teacher.get("username"),
        "expires_at": expires_at.isoformat() + "Z",
    }


def _teacher_public(teacher: dict) -> dict:
    return {
        "id": teacher["id"],
        "teacher_id": teacher["id"],
        "username": teacher.get("username"),
        "display_name": teacher.get("display_name"),
        "is_admin": bool(teacher.get("is_admin")),
        "created_at": teacher.get("created_at"),
        "last_login": teacher.get("last_login"),
        # The password an admin handed out, until the teacher sets their own (#60).
        "initial_password": teacher.get("initial_password"),
        "password_set_by_teacher": not teacher.get("initial_password"),
        "is_active": bool(teacher.get("is_active", 1)),
    }


@router.get("/setup-required")
async def setup_required() -> dict:
    return {"setup_required": await db.count_teachers() == 0}


@router.post("/setup")
async def setup_first_admin(body: SetupRequest) -> dict:
    if await db.count_teachers() > 0:
        raise HTTPException(status_code=403, detail="Setup is already complete.")
    username = _validate_username(body.username)
    _validate_password(body.password)
    teacher = await db.create_teacher(
        username=username,
        password_hash=_hash_secret(body.password),
        display_name=body.display_name,
        is_admin=True,
        # The admin chose this password, so no readable copy is kept.
        initial_password=None,
        created_by=None,
        email=body.email or None,
    )
    return await _create_login_session(teacher)


@router.post("/teacher/login")
async def teacher_login(body: TeacherLoginRequest, request: Request) -> dict:
    account, device = _check_throttle(request, body.username)
    teacher = await db.get_teacher_by_username(body.username)
    # The sign-in form tries teacher sign-in first for every username, so a username
    # that is not a teacher is not a wrong guess; the student sign-in counts it.
    if teacher is None:
        raise HTTPException(status_code=401, detail="Those details did not match.")
    if not _verify_secret(body.password, teacher.get("password_hash")):
        _account_throttle.failed(account)
        _device_throttle.failed(device)
        raise HTTPException(status_code=401, detail="Those details did not match.")
    _account_throttle.succeeded(account)
    return await _create_login_session(teacher)


@router.post("/teacher/logout")
async def teacher_logout(authorization: str | None = Header(default=None, alias="Authorization")) -> dict:
    await db.delete_teacher_session(_bearer_token(authorization))
    return {"success": True}


@router.get("/teacher/me")
async def teacher_me(teacher: dict = Depends(get_current_teacher)) -> dict:
    return {
        "teacher_id": teacher["id"],
        "username": teacher.get("username"),
        "display_name": teacher.get("display_name"),
        "is_admin": bool(teacher.get("is_admin")),
    }


@router.post("/teacher/change-password")
async def teacher_change_password(
    body: TeacherPasswordChangeRequest,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict:
    token = _bearer_token(authorization)
    teacher = await _teacher_from_token(token)
    account, device = _check_throttle(request, teacher.get("username") or teacher["id"])
    if not _verify_secret(body.current_password, teacher.get("password_hash")):
        _account_throttle.failed(account)
        _device_throttle.failed(device)
        raise HTTPException(status_code=401, detail="Those details did not match.")
    _account_throttle.succeeded(account)
    if body.new_password != body.confirm_password:
        raise HTTPException(status_code=422, detail="New passwords do not match.")
    _validate_password(body.new_password)
    await db.update_teacher_password(teacher["id"], _hash_secret(body.new_password))
    await db.invalidate_teacher_sessions(teacher["id"], keep_token=token)
    return {"success": True}


@router.get("/admin/teachers")
async def admin_list_teachers(_: dict = Depends(get_current_admin)) -> list[dict]:
    return [_teacher_public(t) for t in await db.list_teachers(include_inactive=True)]


@router.post("/admin/teachers")
async def admin_create_teacher(body: TeacherCreateRequest, admin: dict = Depends(get_current_admin)) -> dict:
    username = _validate_username(body.username)
    _validate_password(body.password)
    if not await _username_available_for_teacher(username):
        raise HTTPException(status_code=409, detail="Username is already in use.")
    teacher = await db.create_teacher(
        username=username,
        password_hash=_hash_secret(body.password),
        display_name=body.display_name,
        is_admin=body.is_admin,
        initial_password=body.password,
        created_by=admin["id"],
    )
    return _teacher_public(teacher)


@router.put("/admin/teachers/{teacher_id}")
async def admin_update_teacher(
    teacher_id: str,
    body: TeacherUpdateRequest,
    admin: dict = Depends(get_current_admin),
) -> dict:
    existing = await db.get_teacher_by_id(teacher_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    if body.is_admin is False and int(existing.get("is_admin") or 0) == 1:
        if teacher_id == admin["id"]:
            raise HTTPException(status_code=403, detail="You cannot remove admin access from your own account.")
        if await db.count_active_admins() <= 1:
            raise HTTPException(status_code=403, detail="Keep at least one admin teacher active.")
    updated = await db.update_teacher_profile(
        teacher_id,
        display_name=body.display_name,
        is_admin=body.is_admin,
    )
    return _teacher_public(updated)


@router.post("/admin/teachers/{teacher_id}/reset-password")
async def admin_reset_teacher_password(
    teacher_id: str,
    body: TeacherResetPasswordRequest,
    _: dict = Depends(get_current_admin),
) -> dict:
    teacher = await db.get_teacher_by_id(teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    _validate_password(body.new_password)
    await db.update_teacher_password(
        teacher_id,
        _hash_secret(body.new_password),
        initial_password=body.new_password,
    )
    await db.invalidate_teacher_sessions(teacher_id)
    return {"success": True, "new_password": body.new_password}


@router.delete("/admin/teachers/{teacher_id}")
async def admin_delete_teacher(teacher_id: str, admin: dict = Depends(get_current_admin)) -> dict:
    teacher = await db.get_teacher_by_id(teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    if teacher_id == admin["id"]:
        raise HTTPException(status_code=403, detail="You cannot deactivate your own account.")
    if int(teacher.get("is_admin") or 0) == 1 and await db.count_active_admins() <= 1:
        raise HTTPException(status_code=403, detail="Keep at least one admin teacher active.")
    await db.soft_delete_teacher(teacher_id)
    return {"success": True}


@router.get("/student/username-available")
async def student_username_available(username: str = Query(...)) -> dict:
    clean = _validate_username(username)
    return {"username": clean, "available": await _username_available_for_student(clean)}


@router.post("/student/signup")
async def student_signup(body: StudentSignupRequest) -> dict:
    username = _validate_username(body.username)
    _validate_pin(body.pin)
    if body.grade_level not in VALID_GRADE_LEVELS:
        raise HTTPException(status_code=422, detail="Choose a valid grade level.")
    if not await _username_available_for_student(username):
        raise HTTPException(status_code=409, detail="Username is already in use.")
    student = await db.create_registered_student(
        name=body.name,
        username=username,
        pin_hash=_hash_secret(body.pin),
        pin_visible=body.pin,
        language=body.language,
        grade_level=body.grade_level,
    )
    await db.update_last_active(student["id"])
    return {
        "student_id": student["id"],
        "name": student["name"],
        "username": student["username"],
        "token": await _create_student_session(student["id"]),
    }


@router.post("/student/login")
async def student_login(body: StudentLoginRequest, request: Request) -> dict:
    account, device = _check_throttle(request, body.username)
    student = await db.get_student_by_username(body.username)
    if student is None or not _verify_secret(body.pin, student.get("password_hash")):
        _account_throttle.failed(account)
        _device_throttle.failed(device)
        raise HTTPException(status_code=401, detail="That PIN did not match.")
    _account_throttle.succeeded(account)
    await db.update_last_active(student["id"])
    return {
        "student_id": student["id"],
        "token": await _create_student_session(student["id"]),
        "name": student.get("name"),
        "language": student.get("language"),
        "grade_level": student.get("grade_level"),
        "age": student.get("age"),
    }


@router.post("/student/logout")
async def student_logout(authorization: str | None = Header(default=None, alias="Authorization")) -> dict:
    await db.delete_student_session(_bearer_token(authorization))
    return {"success": True}


@router.post("/student/change-pin")
async def student_change_pin(
    body: StudentChangePinRequest,
    request: Request,
    caller: Caller = Depends(get_caller),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict:
    caller.require_student(body.student_id)
    _validate_pin(body.new_pin)
    if body.new_pin != body.confirm_pin:
        raise HTTPException(status_code=422, detail="PINs do not match.")
    student = await db.get_student(body.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    account, device = _check_throttle(request, student.get("username") or student["id"])
    if not _verify_secret(body.current_pin, student.get("password_hash")):
        _account_throttle.failed(account)
        _device_throttle.failed(device)
        raise HTTPException(status_code=401, detail="That PIN did not match.")
    _account_throttle.succeeded(account)
    await db.reset_student_pin(body.student_id, _hash_secret(body.new_pin), body.new_pin)
    keep = _bearer_token(authorization) if caller.student_id == body.student_id else None
    await db.invalidate_student_sessions(body.student_id, keep_token=keep)
    return {"success": True}


@router.get("/admin/students")
async def admin_list_students(_: dict = Depends(get_current_admin)) -> list[dict]:
    return await db.list_students_for_admin(include_pin=True)


@router.post("/admin/students/{student_id}/reset-pin")
async def admin_reset_student_pin(
    student_id: str,
    body: StudentResetPinRequest,
    _: dict = Depends(get_current_admin),
) -> dict:
    _validate_pin(body.new_pin)
    student = await db.reset_student_pin(student_id, _hash_secret(body.new_pin), body.new_pin)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    await db.invalidate_student_sessions(student_id)
    _account_throttle.succeeded(f"user:{_clean_username(student.get('username') or '')}")
    return {"success": True, "new_pin": body.new_pin, "student": student}


@router.post("/admin/students")
async def admin_create_student(
    body: StudentAdminCreateRequest,
    _: dict = Depends(get_current_admin),
) -> dict:
    username = _validate_username(body.username)
    _validate_pin(body.pin)
    if body.grade_level not in VALID_GRADE_LEVELS:
        raise HTTPException(status_code=422, detail="Choose a valid grade level.")
    if not await _username_available_for_student(username):
        raise HTTPException(status_code=409, detail="Username is already in use.")
    student = await db.create_registered_student(
        name=body.name,
        username=username,
        pin_hash=_hash_secret(body.pin),
        pin_visible=body.pin,
        language=body.language,
        grade_level=body.grade_level,
    )
    return {
        "id": student["id"],
        "name": student.get("name"),
        "username": student.get("username"),
        "grade_level": student.get("grade_level"),
        "language": student.get("language"),
        "pin_visible": body.pin,
    }
