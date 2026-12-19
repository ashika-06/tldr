"""Load and validate PDFs, extract page text, render pages. No LLM calls here."""
import pymupdf

# WHY 100: a real text page has thousands of characters; a scanned image page has almost none
# (maybe a stamp or page number).
SCANNED_CHARS_PER_PAGE = 100
MAX_PDF_MB = 50


class AppError(Exception):
    """Every expected failure; main.py turns it into {"error": ..., "code": ...}."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def open_pdf(data: bytes) -> pymupdf.Document:
    if not data.startswith(b"%PDF"):
        raise AppError("BAD_PDF", "This file is not a PDF.")
    if len(data) > MAX_PDF_MB * 1024 * 1024:
        raise AppError("BAD_PDF", f"PDF is larger than {MAX_PDF_MB} MB.", 413)
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise AppError("BAD_PDF", "The PDF is corrupted and cannot be opened.") from exc
    if doc.needs_pass:
        raise AppError("BAD_PDF", "The PDF is password-protected. Remove the password and upload again.")
    if doc.page_count == 0:
        # MuPDF "repairs" broken files into empty documents instead of raising.
        raise AppError("BAD_PDF", "The PDF is corrupted: it has no readable pages.")
    return doc


def extract_pages(doc: pymupdf.Document) -> list[dict]:
    """[{page (1-based), text, blocks: [{rect, text}]}]"""
    pages = []
    for number, page in enumerate(doc, start=1):
        blocks = [{"rect": list(b[:4]), "text": b[4]} for b in page.get_text("blocks") if b[6] == 0]
        pages.append({"page": number, "text": page.get_text(), "blocks": blocks})
    return pages


def is_scanned(pages: list[dict]) -> bool:
    total = sum(len(p["text"].strip()) for p in pages)
    return total / max(len(pages), 1) < SCANNED_CHARS_PER_PAGE


def guess_title(doc: pymupdf.Document) -> str:
    """Largest horizontal text on page 1. Metadata titles are often empty or wrong."""
    lines = []  # (font size, text) in reading order
    for block in doc[0].get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            # WHY dir check: the vertical arXiv stamp in the margin uses a very large font.
            if len(text) > 3 and abs(line["dir"][0] - 1) < 0.01:
                lines.append((max(s["size"] for s in line["spans"]), text))
    if not lines:
        return (doc.metadata or {}).get("title") or ""
    biggest = max(size for size, _ in lines)
    return " ".join(text for size, text in lines if size >= biggest - 0.5)[:200]


def load_pdf(data: bytes) -> dict:
    with open_pdf(data) as doc:
        pages = extract_pages(doc)
        return {"pages": pages, "scanned": is_scanned(pages), "title_guess": guess_title(doc)}


def render_page_png(data: bytes, page: int, zoom: float = 2.0) -> bytes:
    with open_pdf(data) as doc:
        if not 1 <= page <= doc.page_count:
            raise AppError("NOT_FOUND", f"Page {page} does not exist.", 404)
        return doc[page - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


def context_around(pages: list[dict], page: int, radius: int = 1) -> str:
    """Text of a page and its neighbours: the small context sent with /ask, /explain, /equation."""
    return "\n\n".join(
        f"[page {p['page']}]\n{p['text']}" for p in pages if abs(p["page"] - page) <= radius
    )
