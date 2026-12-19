"""Validation metrics over samples/*.pdf -> eval/results.json. Run from backend/:
    .venv\\Scripts\\python.exe eval\\run_eval.py
The /ask metrics are added once /ask exists."""
import asyncio
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import analysis  # noqa: E402
import llm  # noqa: E402
import pdf_utils  # noqa: E402
from pdf_utils import AppError  # noqa: E402

SAMPLES = BACKEND.parent / "samples"


def percent(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


async def evaluate(path: Path) -> dict:
    data, timings = path.read_bytes(), {}
    try:
        doc = {"pdf_bytes": data, **pdf_utils.load_pdf(data)}
        result, complete = await analysis.analyze(doc, timings)
    except AppError as exc:
        return {"paper": path.name, "json_valid": False, "error": exc.code}
    coverage, checks = result["coverage"], result["validation"]
    return {
        "paper": path.name,
        "json_valid": True,
        "complete": complete,
        "coverage_pct": percent(coverage["covered"], coverage["total_sections"]),
        "quotes_verified_pct": percent(checks["quotes_verified"], checks["quotes_total"]),
        "steps_grounded_pct": percent(checks["steps_grounded"], checks["steps_total"]),
        "latency": timings,
    }


async def main() -> None:
    if not llm.key_present():
        sys.exit(llm.NO_KEY_MESSAGE)
    rows = [await evaluate(path) for path in sorted(SAMPLES.glob("*.pdf"))]
    (BACKEND / "eval" / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for row in rows:
        print(" | ".join(f"{key}={value}" for key, value in row.items()))


if __name__ == "__main__":
    asyncio.run(main())
