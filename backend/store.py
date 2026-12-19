"""Documents in memory, backed by backend/cache so they survive a restart.
cache/<hash>.pdf, cache/<hash>.json (complete analyses only) and cache/docs.json (doc_id -> PDF hash)."""
import hashlib
import json
import re
from pathlib import Path

from pdf_utils import AppError, load_pdf

CACHE_DIR = Path(__file__).parent / "cache"
DOCS: dict[str, dict] = {}  # doc_id -> {doc_id, pdf_bytes, pages, scanned, title_guess}


def doc_id_for(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _index() -> dict:
    try:
        return json.loads((CACHE_DIR / "docs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: bytes) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(path)  # atomic: a crash never leaves half a file


def _remember(doc_id: str, pdf_hash: str | None) -> None:
    index = {**_index(), doc_id: pdf_hash}
    _write(CACHE_DIR / "docs.json", json.dumps(index).encode())


def add(data: bytes, info: dict) -> dict:
    doc_id = doc_id_for(data)
    DOCS[doc_id] = {"doc_id": doc_id, "pdf_bytes": data, **info}
    _write(CACHE_DIR / f"{doc_id}.pdf", data)
    _remember(doc_id, doc_id)
    return DOCS[doc_id]


def add_imported(doc_id: str, source: dict | None, analysis: dict, complete: bool) -> None:
    """An imported analysis: shares the open PDF if there is one, else view-only."""
    empty = {"pdf_bytes": None, "pages": [], "scanned": False, "title_guess": analysis.get("title", "")}
    has_pdf = bool(source and source["pdf_bytes"])
    DOCS[doc_id] = {**(source if has_pdf else empty), "doc_id": doc_id, "imported": True}
    _remember(doc_id, doc_id_for(source["pdf_bytes"]) if has_pdf else None)
    keep_analysis(doc_id, analysis, complete)


def get(doc_id: str) -> dict:
    if doc_id in DOCS:
        return DOCS[doc_id]
    index = _index()
    if doc_id in index:  # uploaded before a restart: rebuild from disk
        pdf_hash = index[doc_id]
        path = CACHE_DIR / f"{pdf_hash}.pdf"
        if pdf_hash and path.exists():
            data = path.read_bytes()
            DOCS[doc_id] = {"doc_id": doc_id, "pdf_bytes": data, **load_pdf(data)}
            return DOCS[doc_id]
        if not pdf_hash and load_cache(doc_id):
            DOCS[doc_id] = {"doc_id": doc_id, "pdf_bytes": None, "pages": [], "scanned": False, "title_guess": ""}
            return DOCS[doc_id]
    raise AppError("NOT_FOUND", "Document not found. Upload the PDF again.", 404)


def load_analysis(doc_id: str) -> dict | None:
    """For features: a partial analysis held in memory counts too."""
    return DOCS.get(doc_id, {}).get("analysis") or load_cache(doc_id)


def keep_analysis(doc_id: str, analysis: dict, complete: bool) -> None:
    if complete:
        save_cache(doc_id, analysis)
        DOCS.get(doc_id, {}).pop("analysis", None)
    elif doc_id in DOCS:
        DOCS[doc_id]["analysis"] = analysis  # this session only, never on disk


def _cache_path(doc_id: str) -> Path | None:
    # WHY: doc_id arrives in the URL; only a sha256 may become a file name (no "../").
    return CACHE_DIR / f"{doc_id}.json" if re.fullmatch(r"[0-9a-f]{64}", doc_id) else None


def load_cache(doc_id: str) -> dict | None:
    path = _cache_path(doc_id)
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # a damaged cache file just means "analyse again"


def save_cache(doc_id: str, analysis: dict) -> None:
    path = _cache_path(doc_id)
    if not path:
        return
    CACHE_DIR.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(analysis, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)  # atomic: a crash never leaves half a JSON file
