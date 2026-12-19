"""Run the paper's method on the user's input, one step per model call. Numbers come only from executed code."""
import json
import logging
import math
import re

import groq_api
import llm
import prompts
import store
import tools
from pdf_utils import AppError

log = logging.getLogger("uvicorn.error")

MAX_INPUT = 2000
MAX_TABLE = 8
KINDS = ("table", "list", "matrix", "text", "number")
FAILED = "could not compute"


def tidy(value):
    """3 decimals, at most 8x8, and NaN/infinity shown as text (JSON cannot carry them)."""
    if isinstance(value, float):
        return round(value, 3) if math.isfinite(value) else str(value)
    if isinstance(value, list):
        return [tidy(v) for v in value[:MAX_TABLE]]
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in list(value.items())[:MAX_TABLE * 2]}
    return value


def no_numbers(text: str) -> str:
    """Drops sentences of model prose that contain digits: a number there was not computed."""
    sentences = re.split(r"(?<=[.!?])\s+", str(text or "").strip())
    return " ".join(s for s in sentences if s and not re.search(r"\d", s))


def code_result(outputs: list[str]) -> dict | None:
    """The last RESULT= line that the executed code printed."""
    for output in reversed(outputs):
        for line in reversed(str(output).splitlines()):
            if line.startswith("RESULT="):
                try:
                    value = json.loads(line[len("RESULT="):])
                except ValueError:
                    return None
                return value if isinstance(value, dict) else None
    return None


def blank_step(step: dict, reason: str, failed: bool) -> dict:
    return {
        "id": step["id"], "step_input": None, "operation": no_numbers(step.get("operation")) or step.get("label", ""),
        "output_kind": "text", "output": None, "explain_change": "", "computed": False, "simulated": False,
        "failed": failed, "reason": reason,
    }


async def run_step(step: dict, text: str, previous, skip_gemini: bool) -> tuple[dict, str | None]:
    """Returns (trace step, provider). A step that cannot be computed is marked, never invented."""
    context = {k: step.get(k) for k in ("id", "label", "operation", "input", "output")}
    prompt = prompts.trace_step(json.dumps(context, ensure_ascii=False), text, json.dumps(previous)[:1500])
    try:
        reply, outputs, provider = await llm.code_run(prompt, skip_gemini=skip_gemini)
    except AppError as exc:
        if exc.code in ("NO_KEY", "SAFETY"):
            raise
        log.warning("Trace step %s: no provider could run code (%s)", step["id"], exc.code)
        return blank_step(step, FAILED, True), None
    result = code_result(outputs)
    if result and result.get("applicable") is False:
        return blank_step(step, "not applicable to this input", False), provider
    if not result or result.get("output") is None:
        log.warning("Trace step %s: %s ran code but printed no result", step["id"], provider)
        return blank_step(step, FAILED, True), provider
    return {
        **blank_step(step, "", False),
        "step_input": tidy(result.get("step_input")),
        "output_kind": result.get("output_kind") if result.get("output_kind") in KINDS else "text",
        "output": tidy(result["output"]),
        "explain_change": no_numbers(reply),
        "computed": True,
        "simulated": result.get("simulated") is True,
    }, provider


async def trace(doc_id: str, user_input: str) -> dict:
    analysis = tools.require_analysis(doc_id)
    store.get(doc_id)
    text = user_input.strip()
    if not text or len(text) > MAX_INPUT:
        hint = analysis.get("trace_hint", {}).get("example_input", "")
        reason = "Enter an input first." if not text else f"Input is longer than {MAX_INPUT} characters."
        return {"valid": False, "reason": reason, "suggested_input": str(hint), "steps": [],
                "final": {"output": None, "meaning": ""}}
    steps, providers, previous, meaning = [], [], None, ""
    skip_gemini = False  # after one Gemini failure the rest go straight to Groq, saving quota and time
    for number, step in enumerate(analysis["steps"], start=1):
        groq_api.notice["message"] = f"Tracing step {number} of {len(analysis['steps'])}"
        done, provider = await run_step(step, text, previous, skip_gemini)
        steps.append(done)
        if provider != "gemini":
            skip_gemini = True
        if provider:
            providers.append(provider)
        if done["computed"]:
            previous, meaning = done["output"], done["explain_change"]
    groq_api.notice["message"] = None
    valid = any(s["computed"] for s in steps)
    return {
        "valid": valid,
        "reason": "" if valid else "No step could be computed for this input.",
        "suggested_input": "" if valid else str(analysis.get("trace_hint", {}).get("example_input", "")),
        "steps": steps,
        "final": {"output": previous, "meaning": meaning},
        "provider": " + ".join(dict.fromkeys(providers)),
    }
