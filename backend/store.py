"""Uploaded documents in memory; finished analyses on disk, keyed by the PDF's sha256."""
import hashlib
import json
import re
from pathlib import Path

from pdf_utils import AppError

CACHE_DIR = Path(__file__).parent / "cache"
DOCS: dict[str, dict] = {}  # doc_id -> {doc_id, pdf_bytes, pages, scanned, title_guess}


def doc_id_for(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def add(data: bytes, info: dict) -> dict:
    doc_id = doc_id_for(data)
    DOCS[doc_id] = {"doc_id": doc_id, "pdf_bytes": data, **info}
    return DOCS[doc_id]


def get(doc_id: str) -> dict:
    if doc_id not in DOCS:
        raise AppError("NOT_FOUND", "Document not found. Upload the PDF again.", 404)
    return DOCS[doc_id]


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
