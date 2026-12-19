"""Trace (run the method on the user's input) and regenerate one workflow step."""
import json
import math

import llm
import prompts
import store
import verify
from pdf_utils import AppError

MAX_INPUT = 2000
MAX_TABLE = 8
MAX_STEPS = 14
KINDS = ("table", "list", "matrix", "text", "number")


def require_analysis(doc_id: str) -> dict:
    analysis = store.load_cache(doc_id)
    if not analysis or not analysis.get("steps"):
        raise AppError("NOT_FOUND", "Analyse the paper first.", 404)
    return analysis


def method_summary(analysis: dict) -> str:
    keys = ("id", "label", "input", "operation", "output")
    steps = [{k: str(s.get(k) or "")[:220] for k in keys} for s in analysis["steps"]]
    equations = [{"id": m["id"], "latex": str(m.get("latex"))[:200]} for m in analysis.get("math", [])]
    return json.dumps({"title": analysis.get("title"), "steps": steps, "equations": equations}, ensure_ascii=False)


def tidy(value):
    """3 decimals, at most 8x8, and NaN/infinity shown as text (JSON cannot carry them)."""
    if isinstance(value, float):
        return round(value, 3) if math.isfinite(value) else str(value)
    if isinstance(value, list):
        return [tidy(v) for v in value[:MAX_TABLE]]
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in list(value.items())[:MAX_TABLE * 2]}
    return value


def clean_trace(data: dict, computed: bool, step_ids: set[str]) -> dict:
    steps = []
    for raw in data.get("steps") if isinstance(data.get("steps"), list) else []:
        if not isinstance(raw, dict) or str(raw.get("id")) not in step_ids:
            continue
        steps.append({
            "id": str(raw["id"]),
            "step_input": tidy(raw.get("step_input")),
            "operation": str(raw.get("operation") or ""),
            "output_kind": raw.get("output_kind") if raw.get("output_kind") in KINDS else "text",
            "output": tidy(raw.get("output")),
            "explain_change": str(raw.get("explain_change") or ""),
            # "computed" only if code really ran, whatever the model claims.
            "computed": computed and raw.get("computed") is not False,
            "simulated": raw.get("simulated") is True,
        })
    final = data.get("final") if isinstance(data.get("final"), dict) else {}
    valid = data.get("valid") is not False and bool(steps)
    reason = str(data.get("reason") or "") or ("" if valid else "The method could not be applied to this input.")
    return {
        "valid": valid, "reason": reason, "suggested_input": str(data.get("suggested_input") or ""),
        "steps": steps, "final": {"output": tidy(final.get("output")), "meaning": str(final.get("meaning") or "")},
    }


async def trace(doc_id: str, user_input: str) -> dict:
    analysis = require_analysis(doc_id)
    text = user_input.strip()
    if not text or len(text) > MAX_INPUT:
        hint = analysis.get("trace_hint", {}).get("example_input", "")
        reason = "Enter an input first." if not text else f"Input is longer than {MAX_INPUT} characters."
        return {"valid": False, "reason": reason, "suggested_input": str(hint), "steps": [],
                "final": {"output": None, "meaning": ""}}
    data, provider, computed = await llm.code_json(prompts.trace(method_summary(analysis), text))
    result = clean_trace(data, computed, {s["id"] for s in analysis["steps"]})
    return {**result, "provider": provider}


def replace_step(analysis: dict, step_id: str, new_steps: list[dict]) -> None:
    """The first new step keeps the old id (incoming edges stay); outgoing edges move to the last."""
    ids = [step_id]
    taken = {s["id"] for s in analysis["steps"]}
    for _ in new_steps[1:]:
        extra = ids[-1] + "b"
        while extra in taken:
            extra += "b"
        ids.append(extra)
    for new_id, step in zip(ids, new_steps):
        step["id"] = new_id
    at = next(i for i, s in enumerate(analysis["steps"]) if s["id"] == step_id)
    analysis["steps"][at : at + 1] = new_steps
    for link in analysis["edges"] + analysis["loops"]:
        if link[0] == step_id:
            link[0] = ids[-1]
    analysis["edges"] += [[a, b] for a, b in zip(ids, ids[1:])]


def clean_step(raw: dict, old: dict) -> dict:
    step = {**old, **{k: str(raw[k]) for k in
            ("label", "input", "operation", "output", "purpose", "what", "narration", "analogy") if raw.get(k)}}
    evidence = raw.get("evidence")
    step["evidence"] = [dict(e) for e in evidence if isinstance(e, dict)] if isinstance(evidence, list) else []
    step["evidence"] = step["evidence"] or [dict(e) for e in old.get("evidence", [])]
    return step


async def regenerate(doc_id: str, step_id: str, instruction: str) -> dict:
    analysis = require_analysis(doc_id)
    doc = store.get(doc_id)
    old = next((s for s in analysis["steps"] if s["id"] == step_id), None)
    if not old:
        raise AppError("NOT_FOUND", "That step no longer exists.", 404)
    page_text = next((p["text"] for p in doc["pages"] if p["page"] == old["page"]), "")[:5000]
    data, provider = await llm.small_json(prompts.regenerate(json.dumps(old), instruction[:300], page_text))
    raw = [s for s in data.get("steps", []) if isinstance(s, dict)][: 1 + min(2, MAX_STEPS - len(analysis["steps"]))]
    if not raw:
        raise AppError("LLM_JSON", "The model returned no step. Try again.", 502)
    replace_step(analysis, step_id, [clean_step(r, old) for r in raw])
    if doc["pdf_bytes"]:
        texts = {p["page"]: p["text"] for p in doc["pages"]}
        verify.verify_analysis(analysis, doc["pdf_bytes"], texts)
    store.save_cache(doc_id, analysis)
    return {**{k: analysis[k] for k in ("steps", "edges", "loops", "validation")}, "provider": provider}
