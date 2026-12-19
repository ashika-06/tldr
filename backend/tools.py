"""Regenerate one workflow step."""
import json

import analysis as analyses
import llm
import prompts
import store
import verify
from pdf_utils import AppError

MAX_STEPS = 14


def require_analysis(doc_id: str) -> dict:
    analysis = store.load_analysis(doc_id)
    if not analysis or not analysis.get("steps"):
        raise AppError("NOT_FOUND", "Analyse the paper first.", 404)
    return analysis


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
    analyses.dedupe_links(analysis)
    store.keep_analysis(doc_id, analysis, analyses.is_complete(analysis))
    return {**{k: analysis[k] for k in ("steps", "edges", "loops", "validation")}, "provider": provider}
