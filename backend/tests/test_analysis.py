import analysis
import llm
import store
from pdf_utils import AppError

LINKS = [["S1", "S2"], ["S1", "S2"], ["S2", "S2"], ["S2", "S1"]]


def data():
    return {"steps": [{"id": "S1", "label": "a", "page": 1}, {"id": "S2", "label": "b", "page": 1}],
            "edges": [list(e) for e in LINKS], "loops": [["S2", "S2", "again"], ["S2", "S1", "x"], ["S2", "S1", "x"]]}


def test_edges_are_deduplicated():
    assert analysis.repair(data())["edges"] == [["S1", "S2"], ["S2", "S1"]]


def test_self_loops_are_dropped():
    result = analysis.repair(data())
    assert all(a != b for a, b, *_ in result["edges"] + result["loops"])
    assert len(result["loops"]) == 1


def upload(saved_client, pdf_bytes):
    files = {"file": ("a.pdf", pdf_bytes, "application/pdf")}
    return saved_client.post("/api/upload", files=files).json()["doc_id"]


def client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app, raise_server_exceptions=False)


def test_failed_analysis_writes_nothing(pdf_bytes, monkeypatch, tmp_path):
    async def fail(*args, **kwargs):
        raise AppError("RATE_LIMIT", "busy", 429)

    monkeypatch.setattr(llm, "pdf_json", fail)
    app = client()
    doc_id = upload(app, pdf_bytes)
    reply = app.post(f"/api/analyze/{doc_id}")
    assert reply.status_code == 429 and reply.json()["code"] == "RATE_LIMIT"
    assert not (tmp_path / f"{doc_id}.json").exists()


def test_partial_analysis_is_returned_but_not_saved(pdf_bytes, monkeypatch, tmp_path):
    async def one_pass(pdf, prompt, max_tokens=0):
        if "checking an analysis" in prompt:
            raise AppError("TIMEOUT", "slow", 504)
        return data(), "gemini"

    monkeypatch.setattr(llm, "pdf_json", one_pass)
    app = client()
    doc_id = upload(app, pdf_bytes)
    reply = app.post(f"/api/analyze/{doc_id}")
    assert reply.status_code == 200 and reply.json()["model"] == llm.model_name()
    assert not (tmp_path / f"{doc_id}.json").exists()
    assert store.load_analysis(doc_id)  # still usable in this session
