"""Ask and explain: small context in, evidence-checked Answer out."""
import base64
import binascii
import json
import re

import pymupdf

import llm
import prompts
import store
import verify
from pdf_utils import AppError

SOURCES = ("paper", "background", "inference")
MAX_IMAGE_B64 = 8 * 1024 * 1024
# WHY these caps: they keep the whole prompt near 4-5K tokens, inside Groq's free per-minute limit.
PAGE_CHARS, NEIGHBOUR_CHARS, SELECTION_CHARS = 4000, 1200, 2000


def compact(analysis: dict | None) -> dict:
    """Overview and step outline only, never the whole analysis."""
    if not analysis:
        return {}
    overview = {k: str(v.get("text"))[:300] for k, v in analysis["overview"].items() if isinstance(v, dict)}
    steps = [f"{s['id']} (p.{s['page']}) {s.get('label')}: {str(s.get('operation'))[:120]}" for s in analysis["steps"]]
    return {"title": analysis.get("title"), "overview": overview, "steps": steps}


def page_context(doc: dict, page: int) -> str:
    parts = []
    for p in doc["pages"]:
        if abs(p["page"] - page) <= 1:
            limit = PAGE_CHARS if p["page"] == page else NEIGHBOUR_CHARS
            parts.append(f"[page {p['page']}]\n{p['text'][:limit]}")
    return "\n".join(parts)


def context_block(doc: dict, selection: dict, history: list[dict] | None = None) -> str:
    page = selection.get("page") or 1
    data = {
        "selected_text": str(selection.get("text") or "")[:SELECTION_CHARS] or "(nothing selected: use the whole page)",
        "selected_page": page,
        "analysis": compact(store.load_analysis(doc["doc_id"])),
        "previous_turns": [{"q": str(t.get("q"))[:200], "a": str(t.get("a"))[:400]} for t in (history or [])[-6:]],
    }
    return f"{json.dumps(data, ensure_ascii=False)}\n\nPAGE TEXT:\n{page_context(doc, page)}"


def image_bytes(image_b64: str) -> bytes:
    if len(image_b64) > MAX_IMAGE_B64:
        raise AppError("BAD_PDF", "The selected region is too large. Select a smaller box.", 413)
    try:
        return base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AppError("BAD_PDF", "The selected image could not be read. Select it again.") from exc


def check_evidence(node, doc: dict) -> None:
    items = list(verify.iter_evidence(node))
    if doc["pdf_bytes"]:
        texts = {p["page"]: p["text"] for p in doc["pages"]}
        with pymupdf.open(stream=doc["pdf_bytes"], filetype="pdf") as pdf:
            for item in items:
                verify.verify_evidence(item, pdf, texts)
    else:  # imported analysis without its PDF: nothing to check against
        for item in items:
            item.update(verified=False, score=0, rects=[])


def require_text(doc: dict, selection: dict) -> None:
    if doc["scanned"] and not selection.get("image_b64") and not any(p["text"].strip() for p in doc["pages"]):
        raise AppError("SCANNED", "This PDF is a scan with no readable text. Box-select the region instead.", 422)


def clean_answer(data: dict, doc: dict) -> dict:
    """Forces the Answer shape and checks every quote."""
    segments = []
    for raw in data.get("segments") if isinstance(data.get("segments"), list) else []:
        if not isinstance(raw, dict) or not str(raw.get("text") or "").strip():
            continue
        source = raw.get("source") if raw.get("source") in SOURCES else "inference"
        evidence = [e for e in raw.get("evidence") or [] if isinstance(e, dict)] if isinstance(raw.get("evidence"), list) else []
        # Markdown marks would be read aloud.
        text = re.sub(r"[*`#_$]{1,}", "", str(raw["text"])).strip()
        segments.append({"text": text, "source": source, "evidence": evidence})
    missing = str(data.get("missing_info") or "").strip() or None
    if not segments and not missing:
        raise AppError("LLM_JSON", "The model returned an empty answer. Ask again.", 502)
    analysis = store.load_analysis(doc["doc_id"]) or {}
    steps = {s["id"] for s in analysis.get("steps", [])}
    related = data.get("related_step")
    answer = {
        "segments": segments,
        # WHY built here: speech then matches the shown sentences exactly, so highlighting stays in step.
        "spoken": " ".join(s["text"] for s in segments) or f"The paper doesn't say this. {missing}",
        "missing_info": missing,
        "related_step": related if related in steps else None,
    }
    check_evidence(answer, doc)
    return answer


async def _answer(doc: dict, prompt: str, selection: dict) -> dict:
    if selection.get("image_b64"):  # needs a vision model
        data, provider, partial = await llm.figure_json(image_bytes(selection["image_b64"]), prompt)
        return {**clean_answer(data, doc), "provider": provider, "partial": partial}
    else:
        data, provider = await llm.small_json(prompt)
    return {**clean_answer(data, doc), "provider": provider}


async def ask(doc_id: str, question: str, selection: dict, level: str, history: list[dict]) -> dict:
    doc = store.get(doc_id)
    require_text(doc, selection)
    if not question.strip():
        raise AppError("NOT_FOUND", "Type or say a question first.", 422)
    prompt = prompts.ask(question[:600], level, context_block(doc, selection, history))
    return await _answer(doc, prompt, selection)


async def explain(doc_id: str, selection: dict, level: str) -> dict:
    doc = store.get(doc_id)
    require_text(doc, selection)
    return await _answer(doc, prompts.explain(level, context_block(doc, selection)), selection)
