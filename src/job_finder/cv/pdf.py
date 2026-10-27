"""The text layer of an uploaded CV PDF (worker only: the web app never parses one)."""

import io
import logging

import pypdf

MAX_PAGES = 10
MIN_TEXT = 300  # non-space characters; less means a scan (an image of text)

# pypdf logs every oddity of a broken file; the refusal says enough.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class PdfRefused(Exception):
    """The PDF can't be read as text; `key` is the strings key the phone shows."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def pdf_text(data: bytes) -> str:
    """Every page's text, pages apart by a blank line."""
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PdfRefused("cv.error.encrypted")
        if len(reader.pages) > MAX_PAGES:
            raise PdfRefused("cv.error.too_many_pages")
        text = "\n\n".join(page.extract_text() for page in reader.pages)
    except PdfRefused:
        raise
    except Exception as exc:
        # A broken file can raise nearly anything inside pypdf (AttributeError,
        # IndexError, zlib.error…): all of it means "can't be read".
        raise PdfRefused("cv.error.unreadable") from exc
    if sum(not c.isspace() for c in text) < MIN_TEXT:
        raise PdfRefused("cv.error.scanned")
    return text.strip()
