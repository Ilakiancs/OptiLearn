"""Regression tests for #51: the tutor's agent tools must be offered to Ollama and run."""
import asyncio
import json

import httpx

from app.api.routes import chat as chat_route
from app.services import model_client as mc
from app.services.model_client import ToolCallEvent, model_client


def _fake_ollama(monkeypatch, reply_message):
    """Route model_client's httpx calls to a fake Ollama and record the requests."""
    seen = []

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"message": reply_message, "done": True})

    real_client = httpx.AsyncClient

    def client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(mc.httpx, "AsyncClient", client)
    return seen


def test_complete_with_tools_returns_tool_call_from_ollama_chat(monkeypatch):
    seen = _fake_ollama(monkeypatch, {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": "generate_quiz", "arguments": {"topic": "fractions"}}}],
    })
    tools = [{"name": "generate_quiz", "description": "d", "parameters": {"type": "object", "properties": {}}}]

    result = asyncio.run(model_client.complete_with_tools(
        messages=[{"role": "user", "content": "Give me a quiz on fractions"}],
        tools=tools, image_b64=None,
    ))

    assert isinstance(result, ToolCallEvent)
    assert result.tool_name == "generate_quiz"
    assert result.arguments == {"topic": "fractions"}
    path, body = seen[0]
    assert path == "/api/chat"
    assert body["tools"] == [{"type": "function", "function": tools[0]}]


def test_complete_with_tools_returns_text_when_model_answers(monkeypatch):
    _fake_ollama(monkeypatch, {"role": "assistant", "content": "Fractions are parts of a whole."})
    result = asyncio.run(model_client.complete_with_tools(
        messages=[{"role": "user", "content": "hi"}],
        tools=[{"name": "t", "description": "d", "parameters": {"type": "object", "properties": {}}}],
        image_b64=None,
    ))
    assert result == "Fractions are parts of a whole."


def _chat_events(api_client, student_id, message):
    session = api_client.post("/api/sessions", json={"student_id": student_id}).json()
    with api_client.stream("POST", "/api/chat", json={
        "student_id": student_id, "session_id": session["id"], "message": message,
    }) as r:
        return [json.loads(line[5:]) for line in r.iter_lines() if line.startswith("data:")]


def _fake_stream(*tokens):
    async def stream_chat(**_kwargs):
        for t in tokens:
            yield t
    return stream_chat


def test_chat_runs_quiz_tool_with_server_side_arguments(api_client, student_id, monkeypatch):
    planned = {}

    async def plan(**kwargs):
        planned["tools"] = [t["name"] for t in kwargs["tools"]]
        return ToolCallEvent(tool_name="generate_quiz", arguments={"topic": "fractions", "n": "2"})

    calls = {}

    async def fake_quiz(**kwargs):
        calls.update(kwargs)
        return {"questions": [{"id": "q1", "question": "1/2 + 1/2?", "options": ["1", "2"], "answer": "1", "type": "mcq"}]}

    monkeypatch.setattr(model_client, "complete_with_tools", plan)
    monkeypatch.setattr(model_client, "stream_chat", _fake_stream("Here is ", "your quiz."))
    monkeypatch.setattr(chat_route, "generate_quiz", fake_quiz)

    events = _chat_events(api_client, student_id, "Give me a quiz on fractions")
    types = [e["type"] for e in events]

    assert "tool_start" in types and "tool_done" in types, types
    done = next(e for e in events if e["type"] == "tool_done")
    assert done["tool"] == "generate_quiz" and done["result"]["questions"]
    assert calls["student_id"] == student_id
    assert calls["n"] == 2 and calls["topic"] == "fractions"
    assert calls["language"] and calls["level"]
    # Scores are saved by /api/quiz/submit; the model must not be able to invent one.
    assert "update_progress" not in planned["tools"]


def test_chat_streams_full_answer_when_planner_replies_in_text(api_client, student_id, monkeypatch):
    async def plan(**_kwargs):
        return "A short planning reply that was cut off at 128 tok"

    monkeypatch.setattr(model_client, "complete_with_tools", plan)
    monkeypatch.setattr(model_client, "stream_chat", _fake_stream("You are ", "doing well!"))

    events = _chat_events(api_client, student_id, "How am I doing? what is my progress")
    text = "".join(e["content"] for e in events if e["type"] == "token")

    assert text == "You are doing well!"
    assert [e["type"] for e in events].count("token") == 2


def test_chat_falls_back_to_answer_when_tool_fails(api_client, student_id, monkeypatch):
    async def plan(**_kwargs):
        return ToolCallEvent(tool_name="generate_quiz", arguments={"topic": "fractions"})

    async def broken_quiz(**_kwargs):
        raise ValueError("Model returned invalid JSON for quiz")

    monkeypatch.setattr(model_client, "complete_with_tools", plan)
    monkeypatch.setattr(model_client, "stream_chat", _fake_stream("Let us ", "practise together."))
    monkeypatch.setattr(chat_route, "generate_quiz", broken_quiz)

    events = _chat_events(api_client, student_id, "quiz me on fractions")
    types = [e["type"] for e in events]

    assert "error" not in types, events
    assert "".join(e["content"] for e in events if e["type"] == "token") == "Let us practise together."
    assert types[-1] == "done"
