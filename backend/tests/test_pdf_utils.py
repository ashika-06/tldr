import pymupdf
import pytest

import pdf_utils
from pdf_utils import AppError


def test_load_sample(pdf_bytes):
    info = pdf_utils.load_pdf(pdf_bytes)
    assert len(info["pages"]) == 15
    assert info["scanned"] is False
    assert info["title_guess"] == "Attention Is All You Need"
    assert "Scaled Dot-Product Attention" in info["pages"][3]["text"]
    assert info["pages"][0]["blocks"]


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7 broken"])
def test_bad_files_are_rejected(data):
    with pytest.raises(AppError) as caught:
        pdf_utils.open_pdf(data)
    assert caught.value.code == "BAD_PDF"


def test_password_protected(pdf_bytes):
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    with pytest.raises(AppError, match="password"):
        pdf_utils.open_pdf(locked)


def test_image_only_pdf_is_scanned(pdf_bytes):
    png = pdf_utils.render_page_png(pdf_bytes, 1, zoom=1)
    with pymupdf.open() as doc:
        doc.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), stream=png)
        scanned = doc.tobytes()
    assert pdf_utils.load_pdf(scanned)["scanned"] is True


def test_render_page(pdf_bytes):
    assert pdf_utils.render_page_png(pdf_bytes, 4).startswith(b"\x89PNG")
    with pytest.raises(AppError):
        pdf_utils.render_page_png(pdf_bytes, 99)


def test_context_around(pdf_bytes):
    text = pdf_utils.context_around(pdf_utils.load_pdf(pdf_bytes)["pages"], 4)
    assert "[page 3]" in text and "[page 5]" in text and "[page 6]" not in text
