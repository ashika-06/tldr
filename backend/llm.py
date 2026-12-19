"""The only module that talks to an LLM. One function per task; the provider is chosen here."""
import asyncio
import io
import json
import logging
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import groq_api
import prompts
from pdf_utils import AppError

load_dotenv(Path(__file__).parent / ".env")
log = logging.getLogger("uvicorn.error")

TIMEOUT_S = 90
BACKOFF_S = (2, 4, 8)         # three retries on 503 (busy) or 429 (rate limit)
PROJECT_MODEL = "gemini-3.5-flash"
INLINE_PDF_LIMIT = 18 * 1024 * 1024
GROQ_MAX_CHARS = 20_000       # about 5K tokens; Groq's free tier allows about 8K per minute
NO_KEY_MESSAGE = "Add GEMINI_API_KEY to backend/.env and restart the backend"


def model_name() -> str:
    return os.getenv("GEMINI_MODEL") or PROJECT_MODEL


def check_model() -> None:
    if model_name() != PROJECT_MODEL:
        log.warning("GEMINI_MODEL is %s; this project is tested with %s", model_name(), PROJECT_MODEL)


def key_present() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def require_key() -> None:
    if not key_present():
        raise AppError("NO_KEY", NO_KEY_MESSAGE, 503)


def _client() -> genai.Client:
    require_key()
    # attempts=1 turns off the SDK's own retries so BACKOFF_S is the only retry policy.
    options = types.HttpOptions(timeout=TIMEOUT_S * 1000, retry_options=types.HttpRetryOptions(attempts=1))
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"), http_options=options)


def _translate(exc: Exception) -> AppError:
    if isinstance(exc, errors.APIError):
        if exc.code == 429 and "PerDay" in str(exc):
            return AppError("RATE_LIMIT", f"Today's free Gemini quota for {model_name()} is used up. "
                            "Set GEMINI_MODEL to another Flash model in backend/.env and restart.", 429)
        if exc.code == 429:
            return AppError("RATE_LIMIT", "Gemini is rate limited. Wait, or use a cached analysis.", 429)
        if exc.code == 404:
            return AppError("NOT_FOUND", f"Model {model_name()} is unavailable. Change GEMINI_MODEL.", 502)
        if exc.code in (401, 403) or "api key" in str(exc).lower():
            return AppError("NO_KEY", "GEMINI_API_KEY was rejected. Check backend/.env and restart.", 503)
        return AppError("TIMEOUT", f"Gemini error {exc.code}. Try again.", 502)
    return AppError("TIMEOUT", "Gemini did not respond. Check the network and try again.", 504)


def _check_safety(response) -> None:
    feedback = response.prompt_feedback
    reasons = [str(c.finish_reason) for c in response.candidates or []]
    blocked = ("SAFETY", "PROHIBITED", "BLOCKLIST", "RECITATION")
    if (feedback and feedback.block_reason) or any(b in r for r in reasons for b in blocked):
        raise AppError("SAFETY", "The model refused this content for safety or copyright reasons.", 422)


def _generate(contents: list, config: types.GenerateContentConfig):
    client = _client()
    for attempt in range(len(BACKOFF_S) + 1):
        try:
            response = client.models.generate_content(model=model_name(), contents=contents, config=config)
            _check_safety(response)
            return response
        except AppError:
            raise
        except Exception as exc:
            busy = isinstance(exc, errors.APIError) and exc.code in (429, 503)
            if not busy or attempt == len(BACKOFF_S):
                log.warning("Gemini call failed: %s %s", type(exc).__name__, getattr(exc, "code", ""))
                raise _translate(exc) from exc
            groq_api.notice["message"] = f"Gemini is busy, retrying ({attempt + 1} of {len(BACKOFF_S)})"
            time.sleep(BACKOFF_S[attempt])
            groq_api.notice["message"] = None


def parse_json(text: str) -> dict:
    """Accepts ```json fences and chatter around the object."""
    cleaned = re.sub(r"<think>.*?</think>|```(?:json)?", "", text or "", flags=re.S)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    try:
        # strict=False allows raw newlines inside strings, a common model mistake.
        return json.loads(cleaned[start : end + 1], strict=False)
    except ValueError as exc:
        raise AppError("LLM_JSON", "The model returned invalid JSON. Try again.", 502) from exc


def pdf_part(pdf_bytes: bytes):
    if len(pdf_bytes) <= INLINE_PDF_LIMIT:
        return types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")
    try:
        client = _client()
        return client.files.upload(file=io.BytesIO(pdf_bytes), config={"mime_type": "application/pdf"})
    except AppError:
        raise
    except Exception as exc:
        raise _translate(exc) from exc


def call_json(parts: list, prompt: str, max_tokens: int = 8192) -> dict:
    config = types.GenerateContentConfig(
        response_mime_type="application/json", temperature=0.2, max_output_tokens=max_tokens)
    try:
        return parse_json(_generate([*parts, prompt], config).text)
    except AppError as exc:
        if exc.code != "LLM_JSON":
            raise
        return parse_json(_generate([*parts, prompt + prompts.JSON_ONLY], config).text)


def gemini_code(parts: list, prompt: str) -> tuple[str, list[str]]:
    """Gemini code execution: (reply text, printed outputs). JSON mode cannot be combined with tools."""
    config = types.GenerateContentConfig(
        temperature=0.2, max_output_tokens=32768,
        # Low thinking: the code does the maths, and long thinking ran past the 90 s limit.
        thinking_config=types.ThinkingConfig(thinking_level="low"),
        tools=[types.Tool(code_execution=types.ToolCodeExecution())])
    response = _generate([*parts, prompt], config)
    content = response.candidates[0].content if response.candidates else None
    replies = (content.parts if content else None) or []
    texts = [p.text for p in replies if p.text and not p.thought]
    outputs = [p.code_execution_result.output for p in replies
               if p.code_execution_result and "OK" in str(p.code_execution_result.outcome)]
    if not outputs:
        raise AppError("LLM_JSON", "The model did not run any code.", 502)
    return "\n".join(texts), outputs


def _groq_usable(prompt: str) -> bool:
    return bool(os.getenv("GROQ_API_KEY")) and len(prompt) <= GROQ_MAX_CHARS


# ---- Task routing (each returns the data and which provider answered) ----

async def pdf_json(pdf_bytes: bytes, prompt: str, max_tokens: int = 32768) -> tuple[dict, str]:
    """analyze / coverage / revision / transcription: whole PDF, Gemini only (too big for Groq)."""
    require_key()
    data = await asyncio.to_thread(lambda: call_json([pdf_part(pdf_bytes)], prompt, max_tokens))
    log.info("LLM pdf task answered by gemini")
    return data, "gemini"


async def figure_json(png_bytes: bytes, prompt: str, skip_gemini: bool = False) -> tuple[dict, str, bool]:
    """Images: Gemini, then Qwen on Groq. Returns (data, provider, image_was_shrunk)."""
    if key_present() and not skip_gemini:
        try:
            image = types.Part.from_bytes(data=png_bytes, mime_type="image/png")
            return await asyncio.to_thread(call_json, [image], prompt), "gemini", False
        except AppError as exc:
            if exc.code == "SAFETY" or not os.getenv("GROQ_API_KEY"):
                raise
            log.warning("Gemini vision failed (%s), falling back to Qwen", exc.code)
    elif not os.getenv("GROQ_API_KEY"):
        require_key()
        raise AppError("TIMEOUT", "Gemini could not read the image and no Groq key is set.", 504)
    text, shrunk = await asyncio.to_thread(groq_api.vision_json, png_bytes, prompt)
    return parse_json(text), "Qwen (Groq)", shrunk


async def small_json(prompt: str) -> tuple[dict, str]:
    """ask / explain / what-if: Groq first (lower voice latency), then Gemini, then Groq again."""
    async def from_groq():
        return parse_json(await asyncio.to_thread(groq_api.json_text, prompt)), "groq"

    if _groq_usable(prompt):
        try:
            return await from_groq()
        except AppError as exc:
            if not key_present():
                raise
            log.warning("Groq failed (%s), falling back to Gemini", exc.code)
    require_key()
    try:
        return await asyncio.to_thread(call_json, [], prompt), "gemini"
    except AppError as exc:
        if exc.code not in ("RATE_LIMIT", "TIMEOUT") or not _groq_usable(prompt):
            raise
        return await from_groq()


async def code_run(prompt: str, parts: list | None = None, skip_gemini: bool = False) -> tuple[str, list[str], str]:
    """trace / numerical examples: Gemini code execution, then Groq's code interpreter.
    Numbers are only ever taken from the outputs, so both providers really run code."""
    if key_present() and not skip_gemini:
        try:
            text, outputs = await asyncio.to_thread(gemini_code, parts or [], prompt)
            return text, outputs, "gemini"
        except AppError as exc:
            # Groq's code model cannot see images; a safety refusal must not be retried elsewhere.
            if parts or exc.code in ("SAFETY", "NO_KEY") or not _groq_usable(prompt):
                raise
            log.warning("Gemini code execution failed (%s), falling back to Groq", exc.code)
    if parts or not _groq_usable(prompt):
        require_key()
        raise AppError("TIMEOUT", "Code execution is unavailable right now.", 504)
    text, outputs = await asyncio.to_thread(groq_api.code_run, prompt)
    return text, outputs, "groq"
