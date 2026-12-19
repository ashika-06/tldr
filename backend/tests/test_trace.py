import os
import subprocess
import sys

import pytest

import llm
from pdf_utils import AppError

EXAMPLE = "Q = [[1,0],[0,1]], K = [[1,0],[0,1]], V = [[1,2],[3,4]], d_k = 2"
# Computed in Python from the definition softmax(Q K^T / sqrt(d_k)) V, rounded to 2 decimals.
EXPECTED = [[1.66, 2.66], [2.34, 3.34]]
ATTENTION = """
import json, math
Q = K = [[1, 0], [0, 1]]; V = [[1, 2], [3, 4]]
out = []
for q in Q:
    w = [math.exp(sum(a * b for a, b in zip(q, k)) / math.sqrt(2)) for k in K]
    out.append([sum(wi * v[j] for wi, v in zip(w, V)) / sum(w) for j in range(2)])
print("RESULT=" + json.dumps({"step_input": "Q, K, V", "output": out, "output_kind": "matrix"}))
"""


def execute(code: str) -> str:
    return subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True).stdout


def trace(saved, text=EXAMPLE):
    client, doc_id, _ = saved
    reply = client.post("/api/trace", json={"doc_id": doc_id, "user_input": text})
    assert reply.status_code == 200, reply.json()
    return reply.json()


def test_numbers_come_from_executed_code_not_model_text(saved, monkeypatch):
    wrong_text = "The output is [[1,2],[3,4]]. The weights were applied to the values."
    monkeypatch.setattr(llm, "gemini_code", lambda parts, prompt: (wrong_text, [execute(ATTENTION)]))
    result = trace(saved)
    assert [[round(x, 2) for x in row] for row in result["final"]["output"]] == EXPECTED
    assert all(step["computed"] for step in result["steps"])
    assert result["final"]["meaning"] == "The weights were applied to the values."  # numeric sentence dropped


def test_failure_on_both_providers_gives_null_and_keeps_the_rest(saved, monkeypatch):
    def gemini(parts, prompt):
        if '"id": "S1"' in prompt:
            return "ok", [execute(ATTENTION)]
        raise AppError("TIMEOUT", "down", 504)

    def groq(prompt):
        raise AppError("RATE_LIMIT", "limited", 429)

    monkeypatch.setattr(llm, "gemini_code", gemini)
    monkeypatch.setattr(llm.groq_api, "code_run", groq)
    steps = trace(saved)["steps"]
    assert steps[0]["computed"] and steps[0]["output"]
    assert len(steps) > 1
    for step in steps[1:]:
        assert step["output"] is None and step["failed"] and step["reason"] == "could not compute"


def test_text_without_code_output_is_not_a_result(saved, monkeypatch):
    monkeypatch.setattr(llm, "gemini_code", lambda parts, prompt: ("The answer is 42.", ["no result line"]))
    result = trace(saved)
    assert not result["valid"] and all(s["output"] is None for s in result["steps"])


@pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1: spends real API quota")
def test_live_code_execution_matches():
    import asyncio
    import json

    import prompts
    import tracing

    step = {"id": "S1", "label": "Scaled dot-product attention", "operation": "softmax(Q K^T / sqrt(d_k)) V"}
    done, provider = asyncio.run(tracing.run_step(step, EXAMPLE, None, False))
    print(provider, done["output"])
    assert done["computed"], done["reason"]
    assert [[round(x, 2) for x in row] for row in done["output"]] == EXPECTED
