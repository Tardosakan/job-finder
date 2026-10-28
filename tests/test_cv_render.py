import io
import struct
import zlib
from importlib import resources

from factories import sample_contact, sample_tailored
from pypdf import PdfReader

from job_finder.cv.render import HEADINGS, render_pdf
from job_finder.cv.style import SectionSet

ALL = (
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "languages",
    "qualifications",
)
DEFAULT = SectionSet("default", (), ALL, 2)


def _text(pdf: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)


def _render(cv=None, contact=None, language="hu", sections=DEFAULT):
    return render_pdf(
        cv or sample_tailored(),
        contact or sample_contact(),
        language=language,
        sections=sections,
    )


def test_template_is_packaged():
    text = resources.files("job_finder.cv").joinpath("template.typ").read_text("utf-8")
    assert "cv.json" in text


def test_text_based_and_readable():
    pdf, pages = _render()
    text = _text(pdf)
    assert pages == 1
    assert "Teszt Elek" in text
    assert HEADINGS["hu"]["experience"].upper() in text
    assert "Gépek telepítése" in text
    assert "2023.03" in text and "jelenleg" in text


def test_english_headings_and_dates():
    text = _text(_render(language="en")[0])
    assert "EXPERIENCE" in text and "03/2023" in text and "present" in text


def test_hungarian_letters_survive():
    cv = sample_tailored()
    cv.experience[0].bullets = ["Őrző-védő ügyintézés, űrlapok"]
    assert "Őrző-védő ügyintézés, űrlapok" in _text(_render(cv)[0])


def test_section_order_follows_set():
    sections = SectionSet("x", (), ("skills", "experience"), 2)
    text = _text(_render(sections=sections)[0])
    assert text.index(HEADINGS["hu"]["skills"].upper()) < text.index(
        HEADINGS["hu"]["experience"].upper()
    )
    assert HEADINGS["hu"]["education"].upper() not in text


def test_empty_section_left_out():
    text = _text(_render()[0])
    assert HEADINGS["hu"]["qualifications"].upper() not in text
    assert HEADINGS["hu"]["languages"].upper() in text


def test_contact_from_contact_only():
    contact = sample_contact().model_copy(
        update={"email": "masik@example.org", "links": ["github.com/teszt"]}
    )
    text = _text(_render(contact=contact)[0])
    assert "masik@example.org" in text and "github.com/teszt" in text
    assert "teszt@example.com" not in text


def test_special_characters_are_not_markup():
    cv = sample_tailored()
    cv.experience[0].bullets = ["C# és *csillag* #let x = 1 $ @ref"]
    assert "C# és *csillag* #let x = 1 $ @ref" in _text(_render(cv)[0])


def test_page_count():
    cv = sample_tailored()
    cv.experience[0].bullets = ["Hosszú pont a szakmai tapasztalatról " * 4] * 40
    assert _render(cv)[1] > 2


def test_same_input_same_bytes():
    assert _render()[0] == _render()[0]


def test_skill_levels_in_the_cv_language():
    hu = _text(_render(language="hu")[0])
    assert "Linux (középszintű)" in hu and "intermediate" not in hu
    assert "Linux (intermediate)" in _text(_render(language="en")[0])


def test_data_carries_language():
    from job_finder.cv.render import _data

    for lang in ("hu", "en"):
        assert _data(sample_tailored(), sample_contact(), lang, DEFAULT)["lang"] == lang


def _png() -> bytes:
    """A valid 1x1 grey PNG: the photo's stand-in until photos can be uploaded."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body)
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\x80"))
        + chunk(b"IEND", b"")
    )


def _fonts(pdf: bytes) -> set[str]:
    names: set[str] = set()
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for font in page["/Resources"]["/Font"].values():  # type: ignore[index]
            names.add(str(font.get_object()["/BaseFont"]))
    return names


def _images(pdf: bytes) -> int:
    return sum(len(p.images) for p in PdfReader(io.BytesIO(pdf)).pages)


def test_fonts_are_packaged():
    fonts = resources.files("job_finder.cv").joinpath("fonts")
    for name in ("Lato-Regular.ttf", "Lato-Bold.ttf", "OFL.txt"):
        assert fonts.joinpath(name).is_file()


def test_uses_lato():
    assert all("Lato" in name for name in _fonts(_render()[0]))


def test_headline_is_the_first_job_title():
    from job_finder.cv.render import _data

    cv = sample_tailored()
    data = _data(cv, sample_contact(), "hu", DEFAULT)
    assert data["headline"] == cv.experience[0].title
    cv.experience = []
    assert _data(cv, sample_contact(), "hu", DEFAULT)["headline"] == ""


def test_no_photo_no_image():
    assert _images(_render()[0]) == 0


def test_photo_when_given():
    pdf, pages = render_pdf(
        sample_tailored(),
        sample_contact(),
        language="hu",
        sections=DEFAULT,
        photo=_png(),
    )
    assert _images(pdf) == 1 and pages == 1
