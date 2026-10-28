from datetime import datetime

from factories import sample_png

from job_finder.cv.photo import MAX_PHOTO_BYTES, photo_problem
from job_finder.db.accounts import add_account, has_photo, photo_at, photo_of, set_photo

NOW = datetime(2026, 10, 28, 9, 0).astimezone()
JPEG = b"\xff\xd8\xff"


def test_jpeg_ok():
    assert photo_problem(JPEG + b"x" * 100) is None


def test_png_ok():
    assert photo_problem(sample_png()) is None


def test_empty():
    assert photo_problem(b"") == "photo.error.type"


def test_other_type():
    assert photo_problem(b"GIF89a" + b"x" * 100) == "photo.error.type"


def test_too_big():
    assert photo_problem(JPEG + b"x" * MAX_PHOTO_BYTES) == "photo.error.too_big"


def test_exactly_max_ok():
    assert photo_problem(JPEG + b"x" * (MAX_PHOTO_BYTES - 3)) is None


def test_set_get_remove(db):
    a = add_account(db, "a").id
    b = add_account(db, "b").id
    set_photo(db, a, sample_png(), at=NOW)
    assert photo_of(db, a) == sample_png()
    assert photo_at(db, a) == NOW.isoformat(timespec="seconds")
    assert photo_of(db, b) is None and photo_at(db, b) is None

    assert has_photo(db, a) and not has_photo(db, b)

    set_photo(db, a, None, at=NOW)
    assert photo_of(db, a) is None and not has_photo(db, a)
    # the removal is a change too: an older draft PDF is drawn again on Approve
    assert photo_at(db, a) == NOW.isoformat(timespec="seconds")
