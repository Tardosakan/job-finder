import io

import pytest
from factories import CV_LINES, make_pdf
from pypdf import PdfReader, PdfWriter

from job_finder.cv.pdf import PdfRefused, pdf_text


def _rewritten(data: bytes, *, pages: int = 1, password: str | None = None) -> bytes:
    writer = PdfWriter()
    page = PdfReader(io.BytesIO(data)).pages[0]
    for _ in range(pages):
        writer.add_page(page)
    if password:
        writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _refusal(data: bytes) -> str:
    with pytest.raises(PdfRefused) as caught:
        pdf_text(data)
    return caught.value.key


def test_text_pdf_read():
    text = pdf_text(make_pdf(CV_LINES))
    assert "Teszt Elek" in text
    assert "Minta Zrt." in text


def test_blank_page_is_scanned():
    writer = PdfWriter()
    writer.add_blank_page(595, 842)
    out = io.BytesIO()
    writer.write(out)
    assert _refusal(out.getvalue()) == "cv.error.scanned"


def test_short_text_is_scanned():
    assert _refusal(make_pdf(["Teszt Elek"])) == "cv.error.scanned"


def test_encrypted_refused():
    assert (
        _refusal(_rewritten(make_pdf(CV_LINES), password="x")) == "cv.error.encrypted"
    )


def test_garbage_unreadable():
    assert _refusal(b"%PDF-1.4 nonsense") == "cv.error.unreadable"


def test_eleven_pages_refused():
    data = _rewritten(make_pdf(CV_LINES), pages=11)
    assert _refusal(data) == "cv.error.too_many_pages"
    assert "Teszt Elek" in pdf_text(_rewritten(make_pdf(CV_LINES), pages=10))


def test_any_parser_error_is_unreadable(monkeypatch):
    # pypdf can raise more than its own errors on a broken file (AttributeError,
    # IndexError, zlib.error…): each must end as "unreadable", never crash the worker.
    def broken(*args, **kwargs):
        raise AttributeError("'NoneType' object has no attribute 'get'")

    monkeypatch.setattr("job_finder.cv.pdf.pypdf.PdfReader", broken)
    assert _refusal(make_pdf(CV_LINES)) == "cv.error.unreadable"
