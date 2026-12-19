"""FastAPI app: routes only, logic lives in the modules."""
import asyncio
import logging
from collections import defaultdict

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

import analysis
import llm
import pdf_utils
import store
from pdf_utils import AppError

log = logging.getLogger("uvicorn.error")
app = FastAPI(title="TLDR")
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"])
locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": message, "code": code}, status_code=status)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, exc: RequestValidationError):
    return error(422, "BAD_PDF", "Invalid request. Upload a PDF in the 'file' field.")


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
    return {"ok": True, "model": llm.model_name(), "key_present": llm.key_present()}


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


@app.post("/api/analyze/{doc_id}")
async def analyze(doc_id: str):
    # The lock makes a double click wait for the first run instead of paying twice.
    async with locks[doc_id]:
        cached = store.load_cache(doc_id)
        if cached:
            return cached  # works without a key or network
        result, complete = await analysis.analyze(store.get(doc_id))
        if complete:
            store.save_cache(doc_id, result)
        return result
