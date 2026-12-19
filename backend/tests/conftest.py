import json
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="session")
def pdf_bytes() -> bytes:
    return (BACKEND.parent / "samples" / "attention.pdf").read_bytes()


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """No test may touch the real cache or spend API quota: fake keys, temporary cache."""
    import llm
    import store

    def blocked(*args, **kwargs):
        raise AssertionError("a test tried to call a real model")

    monkeypatch.setattr(store, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(store, "DOCS", {})
    if os.getenv("RUN_LIVE") != "1":
        monkeypatch.setenv("GEMINI_API_KEY", "test")
        monkeypatch.setenv("GROQ_API_KEY", "test")
        monkeypatch.setattr(llm, "_client", blocked)
        monkeypatch.setattr(llm.groq_api.groq, "Groq", blocked)


@pytest.fixture
def saved(pdf_bytes):
    """The sample paper uploaded, with its complete analysis on (temporary) disk."""
    import store
    from fastapi.testclient import TestClient
    import main

    client = TestClient(main.app, raise_server_exceptions=False)
    reply = client.post("/api/upload", files={"file": ("a.pdf", pdf_bytes, "application/pdf")})
    doc_id = reply.json()["doc_id"]
    analysis = json.loads((BACKEND.parent / "samples" / "attention.analysis.json").read_text(encoding="utf-8"))
    store.save_cache(doc_id, analysis)
    return client, doc_id, analysis
