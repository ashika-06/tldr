import base64

import pytest

import llm
import pdf_utils
import store


def restart():
    store.DOCS.clear()  # all that a server restart loses


@pytest.fixture
def models(monkeypatch):
    """Stubbed model replies, so only our own code is under test."""
    answer = {"segments": [{"text": "It shows the model.", "source": "inference"}], "components": [], "flow": [],
              "steps": [{"label": "New label"}], "answer": "Scores get smaller.", "latex": "x"}
    monkeypatch.setattr(llm, "call_json", lambda parts, prompt, max_tokens=0: dict(answer))
    monkeypatch.setattr(llm.groq_api, "json_text", lambda prompt: __import__("json").dumps(answer))
    monkeypatch.setattr(llm, "gemini_code", lambda parts, prompt: ('{"latex": "x"}', ['RESULT={"output": 1, "inputs": "a", "result": 2}']))


def test_figure_works_after_restart(saved, pdf_bytes, models):
    client, doc_id, _ = saved
    restart()
    image = base64.b64encode(pdf_utils.render_page_png(pdf_bytes, 3, zoom=1)).decode()
    reply = client.post("/api/figure", json={"doc_id": doc_id, "page": 3, "image_b64": image})
    assert reply.status_code == 200, reply.json()
    assert reply.json()["provider"] == "gemini"


@pytest.mark.parametrize("path, body", [
    ("ask", {"question": "why?"}),
    ("explain", {}),
    ("equation", {"selection": {"type": "equation", "text": "x", "page": 4}}),
    ("trace", {"user_input": "Q = [[1]]"}),
    ("regenerate-step", {"step_id": "S1"}),
])
def test_routes_work_after_restart(saved, models, path, body):
    client, doc_id, _ = saved
    restart()
    reply = client.post(f"/api/{path}", json={"doc_id": doc_id, **body})
    assert reply.status_code == 200, reply.json()


def test_analyze_returns_saved_analysis_after_restart(saved):
    client, doc_id, analysis = saved
    restart()
    assert client.post(f"/api/analyze/{doc_id}").json()["title"] == analysis["title"]


def test_unknown_document(saved):
    client = saved[0]
    reply = client.post("/api/ask", json={"doc_id": "0" * 64, "question": "why?"})
    assert reply.status_code == 404 and reply.json()["code"] == "NOT_FOUND"
