import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="session")
def pdf_bytes() -> bytes:
    return (BACKEND.parent / "samples" / "attention.pdf").read_bytes()
