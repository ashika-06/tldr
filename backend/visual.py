"""Equation decoder and figure explanation."""
import re

import assist
import llm
import prompts
import store

SOURCES = ("paper", "background", "inference")


def fix_latex(value) -> str:
    """Without JSON mode models under-escape: "\\frac" arrives as form feed + "rac". Put it back."""
    text = str(value or "")
    for control, letter in (("\x0c", "f"), ("\t", "t"), ("\x08", "b"), ("\r", "r")):
        text = text.replace(control, "\\" + letter)
    return re.sub(r"\n(?=abla|eq|u\b)", r"\\n", text)


def _list(value) -> list:
    return value if isinstance(value, list) else []


def clean_equation(data: dict, computed: bool) -> dict:
    example = data.get("numerical_example") if isinstance(data.get("numerical_example"), dict) else {}
    symbols = [{k: str(s.get(k) or "") for k in ("sym", "meaning", "units_or_range")}
               for s in _list(data.get("symbols")) if isinstance(s, dict)]
    for symbol in symbols:
        symbol["sym"] = fix_latex(symbol["sym"])
    return {
        "latex": fix_latex(data.get("latex")),
        "plain_meaning": str(data.get("plain_meaning") or ""),
        "symbols": symbols,
        "step_by_step": [str(s) for s in _list(data.get("step_by_step"))],
        "numerical_example": {
            **{k: str(example.get(k) or "") for k in ("inputs", "computation", "result")},
            "computed": computed,  # true only when code really ran
        },
        "significance": str(data.get("significance") or ""),
        "what_if": None,
        "evidence": [e for e in _list(data.get("evidence")) if isinstance(e, dict)],
    }


async def equation(doc_id: str, selection: dict, what_if: str | None) -> dict:
    doc = store.get(doc_id)
    context = assist.context_block(doc, selection)
    image = assist.image_bytes(selection["image_b64"]) if selection.get("image_b64") else None
    if what_if:
        prompt = prompts.what_if(what_if[:300], context)
        data, provider = await (llm.figure_json(image, prompt) if image else llm.small_json(prompt))
        result = clean_equation({"latex": selection.get("text")}, False)
        source = data.get("source") if data.get("source") in SOURCES else "inference"
        result["what_if"] = {"question": what_if, "answer": str(data.get("answer") or ""), "source": source}
    else:
        parts = [llm.types.Part.from_bytes(data=image, mime_type="image/png")] if image else None
        data, provider, computed = await llm.code_json(prompts.equation(context), parts)
        result = clean_equation(data, computed)
        assist.check_evidence(result, doc)
    return {**result, "provider": provider}


async def figure(doc_id: str, page: int, image_b64: str, question: str | None) -> dict:
    doc = store.get(doc_id)
    context = assist.context_block(doc, {"page": page, "text": "(the attached image of a figure)"})
    data, provider = await llm.figure_json(assist.image_bytes(image_b64), prompts.figure((question or "")[:300], context))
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
    return {**answer, "readable": readable, "components": components, "flow": flow, "provider": provider}
