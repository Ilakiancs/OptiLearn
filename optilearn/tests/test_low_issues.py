"""Regression tests for the low-priority issues assigned to Ilakian.

#67 — a class cannot be saved when it ends before it starts.
#66 — answering a live quiz twice says the answer is saved, even after auto-reveal.
"""


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_schedule_rejects_end_before_start(api_client, teacher_token):
    headers = _auth(teacher_token)
    created = api_client.post("/api/teacher/schedule", headers=headers, json={
        "title": "Maths",
        "start_datetime": "2026-12-10T11:00",
        "end_datetime": "2026-12-10T10:00",
    })
    assert created.status_code == 422
    assert created.json()["detail"] == "The class must end after it starts."

    same_time = api_client.post("/api/teacher/schedule", headers=headers, json={
        "title": "Maths",
        "start_datetime": "2026-12-10T11:00",
        "end_datetime": "2026-12-10T11:00",
    })
    assert same_time.status_code == 422

    saved = api_client.post("/api/teacher/schedule", headers=headers, json={
        "title": "Maths",
        "start_datetime": "2026-12-10T11:00",
        "end_datetime": "2026-12-10T12:00",
    })
    assert saved.status_code == 200, saved.text
    class_id = saved.json()["id"]

    moved_end = api_client.put(
        f"/api/teacher/schedule/{class_id}",
        headers=headers,
        json={"end_datetime": "2026-12-10T10:00"},
    )
    assert moved_end.status_code == 422
    assert moved_end.json()["detail"] == "The class must end after it starts."

    moved_start = api_client.put(
        f"/api/teacher/schedule/{class_id}",
        headers=headers,
        json={"start_datetime": "2026-12-10T13:00"},
    )
    assert moved_start.status_code == 422

    renamed = api_client.put(
        f"/api/teacher/schedule/{class_id}",
        headers=headers,
        json={"title": "Science"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Science"
    assert renamed.json()["end_datetime"].startswith("2026-12-10T12:00")


def _start_quiz(api_client, teacher_token, nicknames):
    headers = _auth(teacher_token)
    quiz = api_client.post("/api/teacher/quiz", headers=headers, json={
        "title": "Quick check",
        "questions": [{
            "question": "What is 2 + 2?",
            "options": ["3", "4"],
            "correct_answer": "4",
        }],
    })
    assert quiz.status_code == 200, quiz.text
    game = api_client.post(
        "/api/live-quiz/games",
        headers=headers,
        json={"quiz_id": quiz.json()["id"]},
    )
    assert game.status_code == 200, game.text
    game_id = game.json()["game_id"]
    participants = []
    for nickname in nicknames:
        joined = api_client.post(
            f"/api/live-quiz/games/{game_id}/join",
            json={"nickname": nickname},
        )
        assert joined.status_code == 200, joined.text
        participants.append(joined.json()["participant_id"])
    started = api_client.post(f"/api/live-quiz/games/{game_id}/next", headers=headers)
    assert started.status_code == 200, started.text
    return game_id, participants


def test_second_answer_is_saved_after_auto_reveal(api_client, teacher_token):
    game_id, (participant_id,) = _start_quiz(api_client, teacher_token, ["Amina"])
    first = api_client.post(
        f"/api/live-quiz/games/{game_id}/answer",
        json={"participant_id": participant_id, "choice_index": 1},
    )
    assert first.status_code == 200, first.text

    # One student means the first answer reveals it. A retry must not say they were late.
    state = api_client.get(f"/api/live-quiz/games/{game_id}")
    assert state.json()["is_answer_revealed"] is True

    second = api_client.post(
        f"/api/live-quiz/games/{game_id}/answer",
        json={"participant_id": participant_id, "choice_index": 0},
    )
    assert second.status_code == 400
    assert second.json()["detail"] == "Your answer is saved."


def test_unanswered_student_is_late_after_reveal(api_client, teacher_token):
    game_id, (first_id, second_id) = _start_quiz(api_client, teacher_token, ["Amina", "Nimal"])
    answered = api_client.post(
        f"/api/live-quiz/games/{game_id}/answer",
        json={"participant_id": first_id, "choice_index": 1},
    )
    assert answered.status_code == 200, answered.text

    revealed = api_client.post(
        f"/api/live-quiz/games/{game_id}/reveal",
        headers=_auth(teacher_token),
    )
    assert revealed.status_code == 200, revealed.text

    retry = api_client.post(
        f"/api/live-quiz/games/{game_id}/answer",
        json={"participant_id": first_id, "choice_index": 0},
    )
    assert retry.status_code == 400
    assert retry.json()["detail"] == "Your answer is saved."

    late = api_client.post(
        f"/api/live-quiz/games/{game_id}/answer",
        json={"participant_id": second_id, "choice_index": 1},
    )
    assert late.status_code == 400
    assert late.json()["detail"] == "Answer already revealed — too late."
