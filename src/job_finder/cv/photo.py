"""Is an uploaded photo one the CV can use: a JPEG or PNG, not too big.

Web-safe: no imports at all. The browser already cropped and shrank it (photo.js).
"""

# The decoded bytes. photo.js sends a 600 x 600 JPEG, far below this.
MAX_PHOTO_BYTES = 1_000_000

JPEG_MARK = b"\xff\xd8\xff"
PNG_MARK = b"\x89PNG\r\n\x1a\n"


def photo_problem(data: bytes) -> str | None:
    """None when `data` is a photo the CV can use, else the error key.

    - It must start with `JPEG_MARK` or `PNG_MARK`, else "photo.error.type"
      (so empty bytes are "photo.error.type" too: the type is checked first).
    - Then it must be at most `MAX_PHOTO_BYTES` long, else "photo.error.too_big".
    """
    if not data.startswith((JPEG_MARK, PNG_MARK)):
        return "photo.error.type"
    if len(data) > MAX_PHOTO_BYTES:
        return "photo.error.too_big"
    return None
