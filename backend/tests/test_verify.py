import pymupdf
import pytest

import pdf_utils
import verify

ABSTRACT = "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks"
BLEU = "Our model achieves 28.4 BLEU on the WMT 2014 English-to-German translation task"


@pytest.fixture(scope="module")
def paper(pdf_bytes):
    texts = {p["page"]: p["text"] for p in pdf_utils.load_pdf(pdf_bytes)["pages"]}
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        yield doc, texts


def check(paper, quote, page):
    return verify.verify_evidence({"page": page, "quote": quote}, *paper)


def test_real_quote_is_verified_with_rects(paper):
    result = check(paper, ABSTRACT, 1)
    assert result["verified"] and result["score"] >= 85 and result["rects"]


def test_page_off_by_one_is_fixed(paper):
    result = check(paper, ABSTRACT, 2)
    assert result["verified"] and result["page"] == 1


def test_page_off_by_far_is_not_searched(paper):
    assert not check(paper, ABSTRACT, 9)["verified"]


def test_invented_quote_is_flagged(paper):
    result = check(paper, "We train a diffusion model on protein folding data with reinforcement learning", 1)
    assert not result["verified"] and result["rects"] == [] and result["page"] == 1


def test_changed_number_is_flagged(paper):
    assert check(paper, BLEU, 1)["verified"]
    assert not check(paper, BLEU.replace("28.4", "41.8"), 1)["verified"]


@pytest.mark.parametrize("quote", ["", "the model", None])
def test_too_short_quote_proves_nothing(paper, quote):
    assert not check(paper, quote, 1)["verified"]


def test_short_page_does_not_match_long_quote():
    assert verify.score_quote(ABSTRACT, "dominant sequence") < 85


def test_normalize():
    assert verify.normalize("ef\ufb01cient trans-\nlation of 25,000") == "efficient translation of 25000"


def test_verify_analysis_counts(pdf_bytes, paper):
    analysis = {
        "overview": {"problem": {"evidence": [{"page": 1, "quote": ABSTRACT}]}},
        "steps": [
            {"evidence": [{"page": 1, "quote": BLEU}]},
            {"evidence": [{"page": 1, "quote": "completely made up sentence about quantum gravity"}]},
        ],
    }
    verify.verify_analysis(analysis, pdf_bytes, paper[1])
    assert analysis["validation"] == {
        "quotes_total": 3, "quotes_verified": 2, "steps_grounded": 1, "steps_total": 2}
    assert [s["verified"] for s in analysis["steps"]] == [True, False]
