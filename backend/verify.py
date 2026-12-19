"""Evidence verification: is each quote really in the paper, and where on the page?"""
import re
import unicodedata

import pymupdf
from rapidfuzz import fuzz

THRESHOLD = 85  # tolerates PDF extraction noise (spacing, symbols), rejects paraphrases
# WHY: very short strings ("the model") match almost any page, so they prove nothing.
MIN_QUOTE_CHARS = 12


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")          # splits ligatures: "ﬁ" -> "fi"
    text = text.replace("\u00ad", "")
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)         # re-join words split across lines
    text = text.translate(str.maketrans("“”‘’–—−", "\"\"''---"))
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)              # 25,000 == 25000
    return " ".join(text.lower().split())


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def score_quote(quote: str, page_text: str) -> int:
    q, page = normalize(quote), normalize(page_text)
    if len(q) < MIN_QUOTE_CHARS or not page:
        return 0
    # WHY: partial_ratio slides the SHORTER string over the longer one, so a near-empty page
    # would "match" a long quote. Compare whole strings in that case.
    if len(page) < len(q):
        score, passage = fuzz.ratio(q, page), page
    else:
        match = fuzz.partial_ratio_alignment(q, page)
        score = match.score
        passage = page[max(match.dest_start - 20, 0) : match.dest_end + 20]
    # WHY: one changed digit barely moves a fuzzy score, yet "41.8 BLEU" instead of "28.4" is a
    # hallucination. Every number in the quote must be in the matched passage; "somewhere on the
    # page" is not enough, because a results page holds many scores that could be swapped.
    if not _numbers(q) <= _numbers(passage):
        score = min(score, THRESHOLD - 1)
    return int(score)


def find_rects(page: pymupdf.Page, quote: str) -> list[list[float]]:
    """Highlight rectangles for the start of the quote; try shorter prefixes if extraction differs."""
    words = quote.split()
    for count in (8, 5, 3):
        hits = page.search_for(" ".join(words[:count]))
        if hits:
            return [[round(v, 2) for v in (r.x0, r.y0, r.x1, r.y1)] for r in hits]
    return []


def verify_evidence(item: dict, doc: pymupdf.Document, texts: dict[int, str]) -> dict:
    """Adds verified, score, rects to one {page, quote}; corrects the page if off by one."""
    quote = str(item.get("quote") or "")
    try:
        cited = int(item.get("page"))
    except (TypeError, ValueError):
        cited = 1
    best_page, best = cited, score_quote(quote, texts.get(cited, ""))
    if best < THRESHOLD:
        for page in (cited - 1, cited + 1):
            score = score_quote(quote, texts.get(page, ""))
            if score > best:
                best_page, best = page, score
    verified = best >= THRESHOLD
    page_no = best_page if verified else cited
    rects = find_rects(doc[page_no - 1], quote) if verified and 1 <= page_no <= doc.page_count else []
    item.update(page=page_no, quote=quote, verified=verified, score=best, rects=rects)
    return item


def iter_evidence(node):
    """Every evidence item anywhere in an Analysis or Answer."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "evidence" and isinstance(value, list):
                yield from (e for e in value if isinstance(e, dict))
            else:
                yield from iter_evidence(value)
    elif isinstance(node, list):
        for value in node:
            yield from iter_evidence(value)


def verify_analysis(analysis: dict, pdf_bytes: bytes, texts: dict[int, str]) -> dict:
    """Verifies all quotes in place and fills analysis['validation']."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        items = [verify_evidence(item, doc, texts) for item in iter_evidence(analysis)]
    steps = analysis.get("steps", [])
    for step in steps:
        step["verified"] = any(e.get("verified") for e in step.get("evidence", []) if isinstance(e, dict))
    analysis["validation"] = {
        "quotes_total": len(items),
        "quotes_verified": sum(e["verified"] for e in items),
        "steps_grounded": sum(s["verified"] for s in steps),
        "steps_total": len(steps),
    }
    return analysis
