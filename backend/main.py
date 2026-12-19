"""FastAPI app: routes only, logic lives in the modules."""
import asyncio
import json
import logging
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

import analysis
import assist
import groq_api
import llm
import pdf_utils
import store
import tools
import tracing
import verify
import visual
from pdf_utils import AppError

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def startup(_: FastAPI):
    llm.check_model()
    yield


app = FastAPI(title="TLDR", lifespan=startup)
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"])
locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


class Selection(BaseModel):
    type: str = "none"
    text: str | None = None
    image_b64: str | None = None
    page: int = 1


class AskBody(BaseModel):
    doc_id: str
    question: str
    selection: Selection = Selection()
    level: str = "intermediate"
    history: list[dict] = []


class ExplainBody(BaseModel):
    doc_id: str
    selection: Selection = Selection()
    level: str = "intermediate"


class TraceBody(BaseModel):
    doc_id: str
    user_input: str


class RegenerateBody(BaseModel):
    doc_id: str
    step_id: str
    instruction: str = ""


class EquationBody(BaseModel):
    doc_id: str
    selection: Selection
    what_if: str | None = None


class FigureBody(BaseModel):
    doc_id: str
    page: int
    image_b64: str
    question: str | None = None


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": message, "code": code}, status_code=status)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, exc: RequestValidationError):
    return error(422, "BAD_PDF", "Invalid request. Check the file or fields that were sent.")


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return error(exc.status_code, "NOT_FOUND", str(exc.detail))


@app.middleware("http")
async def never_crash(request: Request, call_next):
    # The contract has no "internal error" code; TIMEOUT is the closest "try again".
    try:
        return await call_next(request)
    except Exception:
        log.exception("Unhandled error on %s", request.url.path)
        return error(500, "TIMEOUT", "Something went wrong on the server. Try again.")


@app.get("/api/health")
async def health():
    # status: what the server is waiting on, e.g. "Gemini is busy, retrying".
    return {"ok": True, "model": llm.model_name(), "key_present": llm.key_present(),
            "status": groq_api.notice["message"]}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    data = await file.read()
    # Parsed on the event loop on purpose: PyMuPDF is not thread-safe.
    doc = store.add(data, pdf_utils.load_pdf(data))
    return {
        "doc_id": doc["doc_id"],
        "pages": len(doc["pages"]),
        "scanned": doc["scanned"],
        "cached": store.load_cache(doc["doc_id"]) is not None,
        "title_guess": doc["title_guess"],
    }


@app.post("/api/import")
async def import_analysis(data: dict, doc_id: str | None = None):
    """doc_id (optional) is an open PDF: its quotes are then re-checked against that PDF."""
    result = analysis.clean_imported(data)
    new_id = store.doc_id_for(json.dumps(result, sort_keys=True).encode())
    source = store.get(doc_id) if doc_id else None
    if source and source["pdf_bytes"]:
        texts = {p["page"]: p["text"] for p in source["pages"]}
        verify.verify_analysis(result, source["pdf_bytes"], texts)
    store.add_imported(new_id, source, result, analysis.is_complete(result))
    return {"doc_id": new_id}


@app.post("/api/analyze/{doc_id}")
async def analyze(doc_id: str):
    # The lock makes a double click wait for the first run instead of paying twice.
    async with locks[doc_id]:
        cached = store.load_cache(doc_id)
        if cached:
            return analysis.dedupe_links(cached)  # works without a key or network
        doc = store.get(doc_id)
        if doc.get("imported"):
            return doc["analysis"]  # an incomplete import lives in memory only
        # A failure raises here, so nothing is written.
        result, complete = await analysis.analyze(doc)
        store.keep_analysis(doc_id, result, complete)
        return result


@app.post("/api/ask")
async def ask(body: AskBody):
    return await assist.ask(body.doc_id, body.question, body.selection.model_dump(), body.level, body.history)


@app.post("/api/explain")
async def explain(body: ExplainBody):
    return await assist.explain(body.doc_id, body.selection.model_dump(), body.level)


@app.post("/api/trace")
async def trace(body: TraceBody):
    return await tracing.trace(body.doc_id, body.user_input)


@app.post("/api/regenerate-step")
async def regenerate_step(body: RegenerateBody):
    async with locks[body.doc_id]:
        return await tools.regenerate(body.doc_id, body.step_id, body.instruction)


@app.post("/api/equation")
async def equation(body: EquationBody):
    return await visual.equation(body.doc_id, body.selection.model_dump(), body.what_if)


@app.post("/api/figure")
async def figure(body: FigureBody):
    return await visual.figure(body.doc_id, body.page, body.image_b64, body.question)
