"""Validation metrics over samples/*.pdf -> evidence/eval_results.json. Run from backend/:
    .venv\\Scripts\\python.exe eval\\run_eval.py
Always runs on gemini-3.5-flash, the project model."""
import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"  # set before llm loads .env

from fastapi.testclient import TestClient  # noqa: E402

import analysis  # noqa: E402
import llm  # noqa: E402
import main  # noqa: E402
import pdf_utils  # noqa: E402
import store  # noqa: E402
from pdf_utils import AppError  # noqa: E402

ROOT = BACKEND.parent
PAUSE_S = 35  # Groq's free tier allows roughly one of our questions per half minute
# (question, overview field whose page the "user" is looking at)
QUESTIONS = [
    ("What problem does this paper solve?", "problem"),
    ("What is new about the proposed method?", "novelty"),
    ("How does the method work?", "methodology"),
    ("What are the main quantitative results?", "results"),
    ("What limitations or future work does the paper mention?", "future_scope"),
]
UNANSWERABLE = [
    "How many kilograms of CO2 were emitted while training the model?",
    "How much money in US dollars did the cloud computing for this work cost?",
]


def percent(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


async def analysis_metrics(data: bytes) -> tuple[dict, dict | None]:
    timings: dict = {}
    try:
        doc = {"pdf_bytes": data, **pdf_utils.load_pdf(data)}
        result, complete = await analysis.analyze(doc, timings)
    except AppError as exc:
        return {"json_valid": False, "error": f"{exc.code}: {exc.message}", "latency": timings}, None
    coverage, checks = result["coverage"], result["validation"]
    return {
        "json_valid": True,
        "complete": complete,
        "coverage_pct": percent(coverage["covered"], coverage["total_sections"]),
        "quotes_verified_pct": percent(checks["quotes_verified"], checks["quotes_total"]),
        "steps_grounded_pct": percent(checks["steps_grounded"], checks["steps_total"]),
        "latency": timings,
    }, result


def ask(client: TestClient, doc_id: str, question: str, page: int) -> dict:
    start = time.perf_counter()
    reply = client.post("/api/ask", json={"doc_id": doc_id, "question": question,
                                          "selection": {"type": "none", "page": page}})
    body = reply.json()
    row = {"question": question, "page": page, "seconds": round(time.perf_counter() - start, 1)}
    if reply.status_code != 200:
        return {**row, "error": f"{body.get('code')}: {body.get('error')}"}
    quotes = [e for s in body["segments"] for e in s["evidence"]]
    return {**row, "provider": body["provider"], "has_verified_quote": any(e["verified"] for e in quotes),
            "said_not_in_paper": bool(body["missing_info"])}


def question_metrics(client: TestClient, path: Path, known: dict) -> dict:
    with path.open("rb") as pdf:
        doc_id = client.post("/api/upload", files={"file": (path.name, pdf, "application/pdf")}).json()["doc_id"]
    pages = {key: (known["overview"][key]["evidence"] or [{"page": 1}])[0]["page"] for _, key in QUESTIONS}
    rows = []
    for question, key in [*QUESTIONS, *[(q, None) for q in UNANSWERABLE]]:
        rows.append({**ask(client, doc_id, question, pages.get(key, 1)), "answerable": key is not None})
        print("  asked:", question, "->", rows[-1].get("error") or rows[-1]["provider"])
        time.sleep(PAUSE_S)
    good = [r for r in rows if r["answerable"] and "error" not in r]
    bad = [r for r in rows if not r["answerable"] and "error" not in r]
    return {
        "questions": rows,
        "answers_with_verified_quote_pct": percent(sum(r["has_verified_quote"] for r in good), len(good)),
        "not_in_paper_correct_pct": percent(sum(r["said_not_in_paper"] for r in bad), len(bad)),
        "questions_failed": sum("error" in r for r in rows),
    }


def evaluate(client: TestClient, path: Path) -> dict:
    data = path.read_bytes()
    doc_id = store.doc_id_for(data)
    metrics, fresh = asyncio.run(analysis_metrics(data))
    cached = store.load_cache(doc_id)
    metrics["saved_analysis_model"] = (cached or {}).get("model")
    # Never overwrite the analysis the demo relies on, and never save a partial one.
    if fresh and not cached and analysis.is_complete(fresh):
        store.save_cache(doc_id, fresh)
    known = cached or fresh
    if known:
        metrics.update(question_metrics(client, path, known))
    return {"paper": path.name, **metrics}


def run() -> None:
    if not llm.key_present():
        sys.exit(llm.NO_KEY_MESSAGE)
    client = TestClient(main.app)
    rows = [evaluate(client, path) for path in sorted((ROOT / "samples").glob("*.pdf"))]
    now = datetime.now()
    report = {"date": now.date().isoformat(), "run_at": now.isoformat(timespec="minutes"),
              "gemini_model": llm.model_name(), "papers": rows}
    (ROOT / "evidence" / "eval_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    keys = ("json_valid", "coverage_pct", "quotes_verified_pct", "steps_grounded_pct",
            "answers_with_verified_quote_pct", "not_in_paper_correct_pct", "questions_failed", "latency", "error")
    for row in rows:
        print(f"\n{row['paper']}  (model {llm.model_name()})")
        for key in keys:
            if key in row:
                print(f"  {key:34} {row[key]}")


if __name__ == "__main__":
    run()
