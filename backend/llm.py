"""The only module that talks to an LLM. One function per task; the provider is chosen here."""
import asyncio
import io
import json
import logging
import os
import re
import time
from pathlib import Path

import groq
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import prompts
from pdf_utils import AppError

load_dotenv(Path(__file__).parent / ".env")
log = logging.getLogger("uvicorn.error")

TIMEOUT_S = 90
BACKOFF_S = (2, 6)            # two retries on 429 / overload
INLINE_PDF_LIMIT = 18 * 1024 * 1024
GROQ_MAX_CHARS = 20_000       # about 5K tokens; Groq's free tier allows about 8K per minute
NO_KEY_MESSAGE = "Add GEMINI_API_KEY to backend/.env and restart the backend"


def model_name() -> str:
    return os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"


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
            busy = isinstance(exc, errors.APIError) and exc.code in (429, 500, 503)
            if not busy or attempt == len(BACKOFF_S):
                log.warning("Gemini call failed: %s", type(exc).__name__)
                raise _translate(exc) from exc
            time.sleep(BACKOFF_S[attempt])


def parse_json(text: str) -> dict:
    """Accepts ```json fences and chatter around the object."""
    cleaned = re.sub(r"```(?:json)?", "", text or "")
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


def call_with_code(parts: list, prompt: str) -> tuple[dict, bool]:
    """Gemini code execution. Returns (data, computed). JSON mode cannot be combined with tools."""
    config = types.GenerateContentConfig(
        temperature=0.2, max_output_tokens=32768,
        # Low thinking: the code does the maths, and long thinking ran past the 90 s limit.
        thinking_config=types.ThinkingConfig(thinking_level="low"),
        tools=[types.Tool(code_execution=types.ToolCodeExecution())])
    response = _generate([*parts, prompt], config)
    content = response.candidates[0].content if response.candidates else None
    replies = (content.parts if content else None) or []
    texts = [p.text for p in replies if p.text and not p.thought]
    computed = any(p.code_execution_result for p in replies)
    return parse_json(texts[-1] if texts else ""), computed


def _groq_json(prompt: str, effort: str = "low") -> dict:
    client = groq.Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=TIMEOUT_S, max_retries=0)
    # WHY no SDK retry: on 429 it waits up to a minute; falling back to Gemini is faster.
    model = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
    # Low reasoning effort spends fewer of the per-minute tokens and answers sooner.
    extra = {"reasoning_effort": effort} if "gpt-oss" in model else {}
    try:
        reply = client.chat.completions.create(
            model=model, **extra,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}, temperature=0.2)
    except groq.RateLimitError as exc:
        raise AppError("RATE_LIMIT", "Groq is rate limited.", 429) from exc
    except groq.APIError as exc:
        raise AppError("TIMEOUT", "Groq did not respond.", 504) from exc
    return parse_json(reply.choices[0].message.content)


def _groq_usable(prompt: str) -> bool:
    return bool(os.getenv("GROQ_API_KEY")) and len(prompt) <= GROQ_MAX_CHARS


# ---- Task routing (each returns the data and which provider answered) ----

async def pdf_json(pdf_bytes: bytes, prompt: str, max_tokens: int = 32768) -> tuple[dict, str]:
    """analyze / coverage / revision / transcription: whole PDF, Gemini only."""
    require_key()
    data = await asyncio.to_thread(lambda: call_json([pdf_part(pdf_bytes)], prompt, max_tokens))
    log.info("LLM pdf task answered by gemini")
    return data, "gemini"


async def figure_json(png_bytes: bytes, prompt: str) -> tuple[dict, str]:
    require_key()
    image = types.Part.from_bytes(data=png_bytes, mime_type="image/png")
    return await asyncio.to_thread(call_json, [image], prompt), "gemini"


async def small_json(prompt: str) -> tuple[dict, str]:
    """ask / explain / what-if: Groq first (lower voice latency), Gemini as fallback."""
    if _groq_usable(prompt):
        try:
            return await asyncio.to_thread(_groq_json, prompt), "groq"
        except AppError as exc:
            if not key_present():
                raise
            log.warning("Groq failed (%s), falling back to Gemini", exc.code)
    require_key()
    return await asyncio.to_thread(call_json, [], prompt), "gemini"


async def code_json(prompt: str, parts: list | None = None) -> tuple[dict, str, bool]:
    """trace / numerical examples. computed=False means the caller must label it "estimated"."""
    if key_present():
        try:
            data, computed = await asyncio.to_thread(call_with_code, parts or [], prompt)
            return data, "gemini", computed
        except AppError as exc:
            # Groq cannot see images, and a safety refusal must not be retried elsewhere.
            if parts or exc.code in ("SAFETY", "NO_KEY") or not _groq_usable(prompt):
                raise
            log.warning("Gemini code execution failed (%s), falling back to Groq", exc.code)
    if parts or not _groq_usable(prompt):
        require_key()
    # More reasoning here: low effort got simple matrix arithmetic wrong.
    return await asyncio.to_thread(_groq_json, prompt, "medium"), "groq", False
