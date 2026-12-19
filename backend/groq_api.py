"""Groq calls, used only by llm.py. Also owns the status message shown while we wait."""
import base64
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque

import groq
import pymupdf

import prompts
from pdf_utils import AppError

log = logging.getLogger("uvicorn.error")

TIMEOUT_S = 90
TOKENS_PER_MINUTE = 8000       # free-tier limit per model
VISION_TOKENS_PER_MINUTE = 7000  # qwen's input limit is lower
IMAGE_TOKENS = 2048            # Groq counts every image as this many
MAX_IMAGE_B64 = 20 * 1024 * 1024  # documented request limit for qwen vision
VISION_OUTPUT_TOKENS = 1000     # qwen's free output limit per minute; asking for more is rejected
VISION_PROMPT_CHARS = 6_000    # leaves room for the image and the reply within the minute budget

notice: dict = {"message": None}  # read by /api/health for the status bar
_windows: defaultdict[str, deque] = defaultdict(deque)  # model -> [sent_at, tokens]
_lock = threading.Lock()


def _reserve(model: str, estimate: int, limit: int = TOKENS_PER_MINUTE) -> list:
    """Sleeps until this request fits in the last 60 seconds' token budget."""
    while True:
        with _lock:
            window, now = _windows[model], time.monotonic()
            while window and now - window[0][0] >= 60:
                window.popleft()
            # An oversized single request goes through when the window is empty; Groq decides.
            if not window or sum(t for _, t in window) + estimate <= limit:
                window.append([now, estimate])
                return window[-1]
            wait = 60 - (now - window[0][0])
        notice["message"] = f"Waiting {int(wait) + 1} s for Groq's free per-minute limit"
        time.sleep(min(wait, 5) + 0.05)
        notice["message"] = None


def _complete(model: str, content, estimate: int, limit: int = TOKENS_PER_MINUTE, **options):
    entry = _reserve(model, estimate, limit)
    # No SDK retry: it can sleep for a minute. The pause above is the rate control.
    client = groq.Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=TIMEOUT_S, max_retries=0)
    try:
        reply = client.chat.completions.create(
            model=model, temperature=0.2, messages=[{"role": "user", "content": content}], **options)
    except groq.RateLimitError as exc:
        raise AppError("RATE_LIMIT", "Groq is rate limited. Wait a minute and try again.", 429) from exc
    except groq.APIError as exc:
        if "tool_use_failed" in str(exc):  # the model answered without running code
            raise AppError("LLM_JSON", "The model did not run any code.", 502) from exc
        log.warning("Groq call failed: %s %s", type(exc).__name__, str(exc)[:200])
        raise AppError("TIMEOUT", "Groq did not respond. Try again.", 504) from exc
    if reply.usage:
        entry[1] = reply.usage.total_tokens
    return reply.choices[0].message


def _text_model() -> str:
    return os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"


def _effort(level: str) -> dict:
    return {"reasoning_effort": level} if "gpt-oss" in _text_model() else {}


def json_text(prompt: str) -> str:
    message = _complete(_text_model(), prompt, len(prompt) // 4 + 1200,
                        response_format={"type": "json_object"}, **_effort("low"))
    return message.content or ""


def code_run(prompt: str, retry: bool = True) -> tuple[str, list[str]]:
    """Runs Python in Groq's sandbox. Returns (reply text, printed outputs)."""
    try:
        message = _complete(_text_model(), prompt, len(prompt) // 4 + 2000,
                            tools=[{"type": "code_interpreter"}], tool_choice="required", **_effort("low"))
    except AppError as exc:
        if exc.code != "LLM_JSON":
            raise
        # "Does not apply" holds no numbers, so it can be taken without code.
        if re.search(r'"applicable":\s*false', str(getattr(exc.__cause__, "body", ""))):
            return "", ['RESULT={"applicable": false}']
        if not retry:
            raise
        return code_run(prompt + "\nCall the python tool. Do not answer without running code.", retry=False)
    outputs = [t.output for t in message.executed_tools or [] if t.output]
    return message.content or "", outputs


def fit_image(png: bytes, limit: int = MAX_IMAGE_B64) -> tuple[bytes, bool]:
    """Shrinks a crop until its base64 form fits the limit. Returns (png, was_shrunk)."""
    shrunk = False
    while (len(png) + 2) // 3 * 4 > limit:
        source = pymupdf.Pixmap(png)
        width, height = int(source.width * 0.75), int(source.height * 0.75)
        if width < 64 or height < 64:
            break
        png = pymupdf.Pixmap(source, width, height).tobytes("png")
        shrunk = True
    return png, shrunk


def vision_json(png: bytes, prompt: str) -> tuple[str, bool]:
    image, shrunk = fit_image(png)
    url = "data:image/png;base64," + base64.b64encode(image).decode()
    short = prompt[:VISION_PROMPT_CHARS] + "\n\n" + prompts.SHORT_REPLY
    content = [{"type": "text", "text": short}, {"type": "image_url", "image_url": {"url": url}}]
    model = os.getenv("GROQ_FIGURE_MODEL") or "qwen/qwen3.8-27b"
    message = _complete(model, content, len(short) // 4 + IMAGE_TOKENS + 1200, VISION_TOKENS_PER_MINUTE,
                        response_format={"type": "json_object"}, reasoning_effort="none",
                        max_completion_tokens=VISION_OUTPUT_TOKENS)
    return message.content or "", shrunk
