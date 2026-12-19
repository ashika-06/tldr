"""Equation decoder and figure explanation."""
import json
import re

import assist
import llm
import prompts
import store
from pdf_utils import AppError
from tracing import FAILED, code_result, no_numbers, tidy

SOURCES = ("paper", "background", "inference")


def fix_latex(value) -> str:
    """Without JSON mode models under-escape: "\\frac" arrives as form feed + "rac". Put it back."""
    text = str(value or "")
    for control, letter in (("\x0c", "f"), ("\t", "t"), ("\x08", "b"), ("\r", "r")):
        text = text.replace(control, "\\" + letter)
    return re.sub(r"\n(?=abla|eq|u\b)", r"\\n", text)


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _text(value) -> str:
    value = tidy(value)
    return value if isinstance(value, str) else json.dumps(value)


def clean_equation(data: dict, example: dict | None) -> dict:
    """`example` is what the executed code printed; numbers written in the reply text are ignored."""
    symbols = [{k: str(s.get(k) or "") for k in ("sym", "meaning", "units_or_range")}
               for s in _list(data.get("symbols")) if isinstance(s, dict)]
    for symbol in symbols:
        symbol["sym"] = fix_latex(symbol["sym"])
    computed = bool(example) and example.get("result") is not None
    shown = {k: _text(example.get(k)) if computed else "" for k in ("inputs", "computation")}
    return {
        "latex": fix_latex(data.get("latex")),
        "plain_meaning": str(data.get("plain_meaning") or ""),
        "symbols": symbols,
        "step_by_step": [str(s) for s in _list(data.get("step_by_step"))],
        "numerical_example": {**shown, "result": _text(example.get("result")) if computed else None,
                              "computed": computed, "reason": "" if computed else FAILED},
        "significance": str(data.get("significance") or ""),
        "what_if": None,
        "evidence": [e for e in _list(data.get("evidence")) if isinstance(e, dict)],
    }


async def _decode(context: str, image: bytes | None) -> tuple[dict, dict | None, str]:
    """(description, executed example, provider)."""
    parts = [llm.types.Part.from_bytes(data=image, mime_type="image/png")] if image else None
    try:
        text, outputs, provider = await llm.code_run(prompts.equation(context), parts)
        return llm.parse_json(text), code_result(outputs), provider
    except AppError as exc:
        if exc.code in ("NO_KEY", "SAFETY"):
            raise
    # Code could not run: still explain the equation, with no numbers.
    if image:
        data, provider, _ = await llm.figure_json(image, prompts.equation_no_code(context), skip_gemini=True)
    else:
        data, provider = await llm.small_json(prompts.equation_no_code(context))
    return data, None, provider


async def equation(doc_id: str, selection: dict, what_if: str | None) -> dict:
    doc = store.get(doc_id)
    context = assist.context_block(doc, selection)
    image = assist.image_bytes(selection["image_b64"]) if selection.get("image_b64") else None
    if what_if:
        prompt = prompts.what_if(what_if[:300], context)
        if image:
            data, provider, _ = await llm.figure_json(image, prompt)
        else:
            data, provider = await llm.small_json(prompt)
        result = clean_equation({"latex": selection.get("text")}, None)
        source = data.get("source") if data.get("source") in SOURCES else "inference"
        answer = no_numbers(data.get("answer")) or "No answer without computed numbers. Change the input in Trace to see it."
        result["what_if"] = {"question": what_if, "answer": answer, "source": source}
    else:
        data, example, provider = await _decode(context, image)
        result = clean_equation(data, example)
        assist.check_evidence(result, doc)
    return {**result, "provider": provider}


async def figure(doc_id: str, page: int, image_b64: str, question: str | None) -> dict:
    doc = store.get(doc_id)
    context = assist.context_block(doc, {"page": page, "text": "(the attached image of a figure)"})
    data, provider, partial = await llm.figure_json(assist.image_bytes(image_b64), prompts.figure((question or "")[:300], context))
    readable = data.get("readable") is not False
    components = [
        {"id": str(c.get("id") or i), "name": str(c.get("name") or ""), "role": str(c.get("role") or "")}
        for i, c in enumerate(_list(data.get("components"))) if isinstance(c, dict)
    ] if readable else []
    ids = {c["id"] for c in components}
    flow = [[str(f[0]), str(f[1]), str(f[2]) if len(f) > 2 else ""] for f in _list(data.get("flow"))
            if isinstance(f, list) and len(f) >= 2 and str(f[0]) in ids and str(f[1]) in ids]
    if not readable and not data.get("missing_info"):
        data["missing_info"] = "The image is unclear."
    answer = assist.clean_answer(data, doc)
    return {**answer, "readable": readable, "components": components, "flow": flow,
            "provider": provider, "partial": partial}
