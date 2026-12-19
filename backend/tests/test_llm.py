import asyncio

import pytest
from google.genai import errors

import groq_api
import llm
import pdf_utils


class Busy:
    calls = 0

    class models:
        @staticmethod
        def generate_content(**kwargs):
            Busy.calls += 1
            raise errors.APIError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})


def test_busy_gemini_retries_three_times_then_groq(monkeypatch):
    waits, seen = [], []
    Busy.calls = 0
    monkeypatch.setattr(llm, "_client", lambda: Busy)
    monkeypatch.setattr(llm.time, "sleep", lambda s: (waits.append(s), seen.append(groq_api.notice["message"])))
    monkeypatch.setattr(groq_api, "code_run", lambda prompt: ("ok", ["RESULT={}"]))
    text, outputs, provider = asyncio.run(llm.code_run("p"))
    assert (Busy.calls, waits, provider) == (4, [2, 4, 8], "groq")
    assert seen[0].startswith("Gemini is busy, retrying") and groq_api.notice["message"] is None


def test_groq_pause_waits_for_the_minute_budget(monkeypatch):
    clock, waits = [1000.0], []

    def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(groq_api.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(groq_api.time, "sleep", sleep)
    groq_api._windows.clear()
    groq_api._reserve("m", 5000)
    assert not waits
    groq_api._reserve("m", 5000)
    assert 59 <= sum(waits) <= 66


def test_large_crop_is_shrunk_and_reported(pdf_bytes):
    png = pdf_utils.render_page_png(pdf_bytes, 3)
    assert groq_api.fit_image(png) == (png, False)
    small, shrunk = groq_api.fit_image(png, limit=len(png) // 2)
    assert shrunk and len(small) < len(png)


def test_figure_falls_back_to_qwen(monkeypatch):
    def down(*args, **kwargs):
        raise pdf_utils.AppError("TIMEOUT", "down", 504)

    monkeypatch.setattr(llm, "call_json", down)
    monkeypatch.setattr(groq_api, "vision_json", lambda png, prompt: ('{"a": 1}', True))
    assert asyncio.run(llm.figure_json(b"x", "p")) == ({"a": 1}, "Qwen (Groq)", True)


@pytest.mark.parametrize("code", ["BAD_PDF", "NOT_FOUND"])
def test_errors_are_json_without_stack_traces(code, monkeypatch):
    from fastapi.testclient import TestClient
    import main

    def boom(data):
        raise RuntimeError("secret internal detail")

    client = TestClient(main.app, raise_server_exceptions=False)
    if code == "BAD_PDF":
        reply = client.post("/api/upload", files={"file": ("a.txt", b"hello", "text/plain")})
    else:
        reply = client.get("/api/nothing")
    assert reply.json()["code"] == code
    monkeypatch.setattr(pdf_utils, "load_pdf", boom)
    crash = client.post("/api/upload", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert set(crash.json()) == {"error", "code"}
    assert "secret" not in crash.text and "Traceback" not in crash.text


def test_groq_answer_without_code_is_skipped_only_if_not_applicable(monkeypatch):
    def refuse(body):
        def complete(*args, **kwargs):
            cause = Exception("tool_use_failed")
            cause.body = body
            raise pdf_utils.AppError("LLM_JSON", "no code", 502) from cause
        return complete

    monkeypatch.setattr(groq_api, "_complete", refuse({"failed_generation": 'RESULT={"applicable": false}'}))
    assert groq_api.code_run("p")[1] == ['RESULT={"applicable": false}']
    # A number typed without code is never accepted.
    monkeypatch.setattr(groq_api, "_complete", refuse({"failed_generation": 'RESULT={"output": 5}'}))
    with pytest.raises(pdf_utils.AppError):
        groq_api.code_run("p")
