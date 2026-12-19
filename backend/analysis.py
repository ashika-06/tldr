"""Pass 1 extract, pass 2 coverage, JSON repair, then evidence verification.
Pass 3 (revision notes) is not built yet."""
import json
import logging
import time

import llm
import prompts
import verify
from pdf_utils import AppError

log = logging.getLogger("uvicorn.error")

MAX_STEPS = 14
MIN_WHAT_WORDS = 60
# WHY: long papers overflow the output budget and the free-tier limits.
MAX_PAGES = 40
CLAIMS = ("problem", "research_gap", "novelty", "methodology", "results", "limitations", "future_scope")


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _dicts(value) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _strings(value) -> list[str]:
    return [str(v) for v in value if v] if isinstance(value, list) else []


def _page(value) -> int:
    try:
        return max(int(value), 1)
    except (TypeError, ValueError):
        return 1


def _unique_ids(items: list[dict], prefix: str) -> None:
    seen: set[str] = set()
    for number, item in enumerate(items, start=1):
        item_id = str(item.get("id") or f"{prefix}{number}")
        while item_id in seen:
            item_id += "b"
        seen.add(item_id)
        item["id"] = item_id


def _repair_overview(overview: dict) -> dict:
    for key in CLAIMS:
        claim = _dict(overview.get(key))
        overview[key] = {"text": str(claim.get("text") or ""), "evidence": _dicts(claim.get("evidence"))}
    overview["datasets"] = _dicts(overview.get("datasets"))
    overview["prerequisites"] = _dicts(overview.get("prerequisites"))
    return overview


def dedupe_links(a: dict) -> dict:
    """One link per from->to pair, and no step pointing at itself."""
    for key in ("edges", "loops"):
        unique = {(str(l[0]), str(l[1])): l for l in a.get(key) or [] if str(l[0]) != str(l[1])}
        a[key] = list(unique.values())
    return a


def is_complete(a: dict) -> bool:
    """Only an analysis passing this is written to disk: a failed or partial one must be retried."""
    overview, steps = a.get("overview") or {}, a.get("steps") or []
    claims = all((overview.get(k) or {}).get("text") for k in ("problem", "methodology", "results"))
    fields = all(s.get("id") and s.get("label") and s.get("narration") and s.get("page") for s in steps)
    return bool(
        a.get("title") and a.get("paper_type") != "not_a_paper" and claims and fields and len(steps) >= 5
        and (a.get("coverage") or {}).get("total_sections")
        and (a.get("validation") or {}).get("steps_total")
        and not (a.get("validation") or {}).get("limited"))


def repair(data: dict) -> dict:
    """The frontend relies on every key existing with the right type."""
    a = dict(data)
    a["version"] = 2
    for key, default in (("paper_type", "method"), ("language", "en"), ("title", ""),
                         ("authors", ""), ("one_line", "")):
        a[key] = str(a.get(key) or default)
    a["overview"] = _repair_overview(_dict(a.get("overview")))
    a["levels"] = {k: str(_dict(a.get("levels")).get(k) or "") for k in ("beginner", "intermediate", "advanced")}
    a["math"] = _dicts(a.get("math"))
    _unique_ids(a["math"], "E")
    steps = _dicts(a.get("steps"))[:MAX_STEPS]
    _unique_ids(steps, "S")
    equations = {m["id"] for m in a["math"]}
    for step in steps:
        step["page"] = _page(step.get("page"))
        step["evidence"] = _dicts(step.get("evidence"))
        step["equation_ids"] = [e for e in _strings(step.get("equation_ids")) if e in equations]
        # Every step needs something to speak.
        step["narration"] = str(step.get("narration") or step.get("what") or step.get("label") or "")
    a["steps"] = steps
    ids = {s["id"] for s in steps}
    pairs = a.get("edges") if isinstance(a.get("edges"), list) else []
    a["edges"] = [e for e in pairs if isinstance(e, list) and len(e) == 2 and all(str(x) in ids for x in e)]
    loops = a.get("loops") if isinstance(a.get("loops"), list) else []
    a["loops"] = [l for l in loops if isinstance(l, list) and len(l) == 3 and all(str(x) in ids for x in l[:2])]
    for key in ("sections", "glossary"):
        a[key] = _dicts(a.get(key))
    a["key_points"] = _strings(a.get("key_points"))
    a["hardware"] = a.get("hardware") if isinstance(a.get("hardware"), dict) else None
    a["trace_hint"] = _dict(a.get("trace_hint")) or {"input_type": "", "example_input": ""}
    a.setdefault("coverage", {"total_sections": 0, "covered": 0, "missing_added": []})
    a["revision"] = None
    return dedupe_links(a)


def merge_coverage(analysis: dict, found: dict) -> dict:
    missing = _dict(found.get("missing"))
    before = {s["id"] for s in analysis["steps"]}
    for key in ("steps", "edges", "math", "glossary", "key_points"):
        extra = missing.get(key)
        if isinstance(extra, list):
            analysis[key] = analysis[key] + extra
    analysis["sections"] = _dicts(found.get("sections"))
    merged = repair(analysis)
    ids = {s["id"] for s in merged["steps"]}
    covered = sum(any(i in ids for i in _strings(s.get("covered_by"))) for s in merged["sections"])
    merged["coverage"] = {
        "total_sections": len(merged["sections"]),
        "covered": covered,
        "missing_added": [str(s.get("label") or s["id"]) for s in merged["steps"] if s["id"] not in before],
    }
    return merged


async def _expand_short_steps(analysis: dict, pdf_bytes: bytes) -> None:
    short = [s for s in analysis["steps"] if len(str(s.get("what") or "").split()) < MIN_WHAT_WORDS]
    if not short:
        return
    # One call for all short steps: one call per step would hit the rate limit.
    brief = [{k: s.get(k) for k in ("id", "label", "page", "what")} for s in short]
    try:
        data, _ = await llm.pdf_json(pdf_bytes, prompts.EXPAND_STEPS + json.dumps(brief))
    except AppError as exc:
        log.warning("Could not expand short steps: %s", exc.code)
        return
    better = {str(s.get("id")): str(s.get("what") or "") for s in _dicts(data.get("steps"))}
    for step in short:
        if len(better.get(step["id"], "").split()) > len(str(step.get("what") or "").split()):
            step["what"] = better[step["id"]]


async def _page_texts(doc: dict) -> tuple[dict[int, str], bool]:
    """Page text used for verification; scanned PDFs are transcribed first."""
    texts = {p["page"]: p["text"] for p in doc["pages"]}
    if not doc["scanned"]:
        return texts, False
    try:
        data, _ = await llm.pdf_json(doc["pdf_bytes"], prompts.TRANSCRIBE, max_tokens=65536)
        return {_page(p.get("page")): str(p.get("text") or "") for p in _dicts(data.get("pages"))}, False
    except AppError as exc:
        log.warning("Transcription failed (%s): verification is limited", exc.code)
        return texts, True


def clean_imported(data: dict) -> dict:
    """An imported analysis.json is untrusted: check the shape and fix types."""
    if not isinstance(data, dict) or data.get("version") != 2 or not isinstance(data.get("overview"), dict):
        raise AppError("LLM_JSON", "This is not a TLDR analysis.json (version 2).", 422)
    result = repair(data)
    for item in verify.iter_evidence(result):
        rects = item.get("rects") if isinstance(item.get("rects"), list) else []
        item.update(
            page=_page(item.get("page")), quote=str(item.get("quote") or ""),
            verified=item.get("verified") is True,
            rects=[r for r in rects if isinstance(r, list) and len(r) == 4
                   and all(isinstance(v, (int, float)) for v in r)])
    result["validation"] = _dict(result.get("validation")) or {
        "quotes_total": 0, "quotes_verified": 0, "steps_grounded": 0, "steps_total": 0}
    return result


async def analyze(doc: dict, timings: dict | None = None) -> tuple[dict, bool]:
    """Returns (analysis, complete). Only a complete analysis should be cached."""
    if len(doc["pages"]) > MAX_PAGES:
        raise AppError("BAD_PDF", f"This PDF has more than {MAX_PAGES} pages. Upload only the pages you need.", 413)
    timings = timings if timings is not None else {}
    clock = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal clock
        timings[name], clock = round(time.perf_counter() - clock, 2), time.perf_counter()

    data, _ = await llm.pdf_json(doc["pdf_bytes"], prompts.ANALYZE)
    result, complete = repair(data), True
    result["model"] = llm.model_name()
    lap("pass1_s")
    if result["paper_type"] != "not_a_paper":
        if not result["steps"]:
            raise AppError("LLM_JSON", "The model returned no workflow steps. Try again.", 502)
        try:
            found, _ = await llm.pdf_json(doc["pdf_bytes"], prompts.COVERAGE + json.dumps(result))
            result = merge_coverage(result, found)
        except AppError as exc:
            # Keep pass 1 usable, but leave it uncached so the next request retries coverage.
            log.warning("Coverage pass failed: %s", exc.code)
            complete = False
        await _expand_short_steps(result, doc["pdf_bytes"])
        lap("pass2_s")
    texts, limited = await _page_texts(doc)
    verify.verify_analysis(result, doc["pdf_bytes"], texts)
    if limited:
        result["validation"]["limited"] = True
        complete = False
    lap("verify_s")
    return result, complete and is_complete(result)
