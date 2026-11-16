import io
from importlib import resources

import pytest
from factories import sample_contact, sample_png, sample_tailored
from pypdf import PdfReader

from job_finder.cv.links import display_url, href
from job_finder.cv.model import PortfolioItem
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
    "portfolio",
)
DEFAULT = SectionSet("default", (), ALL, 2)


def _text(pdf: bytes) -> str:
    """The PDF's words in reading order, with runs of spaces and line breaks made one
    space: a long section name may wrap in its narrow column."""
    pages = (p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    return " ".join(" ".join(pages).split())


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
    assert "Gépeket telepítettem" in text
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
    assert "Linux – középszintű" in hu and "intermediate" not in hu
    assert "Linux – intermediate" in _text(_render(language="en")[0])


def test_data_carries_language():
    from job_finder.cv.render import _data

    for lang in ("hu", "en"):
        assert (
            _data(sample_tailored(), sample_contact(), lang, DEFAULT, headline=None)[
                "lang"
            ]
            == lang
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


def test_headline_falls_back_to_first_job():
    from job_finder.cv.render import _data

    cv = sample_tailored()
    for headline in (None, ""):
        data = _data(cv, sample_contact(), "hu", DEFAULT, headline=headline)
        assert data["headline"] == cv.experience[0].title
    cv.experience = []
    assert _data(cv, sample_contact(), "hu", DEFAULT, headline=None)["headline"] == ""


def test_headline_is_the_job_applied_for():
    from job_finder.cv.render import _data

    data = _data(
        sample_tailored(),
        sample_contact(),
        "hu",
        DEFAULT,
        headline="Junior SOC Analyst",
    )
    assert data["headline"] == "Junior SOC Analyst"


def test_no_photo_no_image():
    assert _images(_render()[0]) == 0


def test_photo_when_given():
    pdf, pages = render_pdf(
        sample_tailored(),
        sample_contact(),
        language="hu",
        sections=DEFAULT,
        photo=sample_png(),
    )
    assert _images(pdf) == 1 and pages == 1


# ---- layout B: the birth date and licence line --------------------------------------


def test_long_date_hungarian():
    from job_finder.cv.render import long_date

    assert long_date("2002-10-28", "hu") == "2002. október 28."


def test_long_date_english():
    from job_finder.cv.render import long_date

    assert long_date("2002-10-28", "en") == "28 October 2002"


def test_long_date_no_leading_zero():
    from job_finder.cv.render import long_date

    assert long_date("2002-01-05", "hu") == "2002. január 5."
    assert long_date("2002-01-05", "en") == "5 January 2002"


def _personal(birth_date=None, licence=None):
    return sample_contact().model_copy(
        update={"birth_date": birth_date, "driving_licence": licence}
    )


def test_personal_line_both_fields():
    from job_finder.cv.render import personal_line

    contact = _personal("2002-10-28", "B")
    assert (
        personal_line(contact, "hu") == "Született: 2002. október 28. · Jogosítvány: B"
    )
    assert personal_line(contact, "en") == "Born: 28 October 2002 · Driving licence: B"


def test_personal_line_only_licence():
    from job_finder.cv.render import personal_line

    assert personal_line(_personal(licence="B"), "hu") == "Jogosítvány: B"


def test_personal_line_empty():
    from job_finder.cv.render import personal_line

    assert personal_line(_personal(), "hu") == ""


def test_personal_line_under_contact_in_pdf():
    text = _text(_render(contact=_personal("2002-10-28", "B"))[0])
    assert "Jogosítvány: B" in text
    assert text.index("teszt@example.com") < text.index("Született")
    assert text.index("Született") < text.index(HEADINGS["hu"]["summary"].upper())


def test_no_personal_line_without_fields():
    text = _text(_render()[0])
    assert "Született" not in text and "Jogosítvány" not in text


def test_label_reads_before_its_content():
    cv = sample_tailored()
    text = _text(_render(cv)[0])
    label = text.index(HEADINGS["hu"]["experience"].upper())
    employer = text.index(cv.experience[0].employer)
    assert label < employer < text.index(cv.experience[0].bullets[0])


def test_many_jobs_page_count():
    cv = sample_tailored()
    job = cv.experience[0]
    cv.experience = [
        job.model_copy(
            update={"bullets": ["Felhasználókat támogattam, hibajegyek"] * 5}
        )
    ] * 8
    pdf, pages = _render(cv)
    reader = PdfReader(io.BytesIO(pdf))
    # Eight jobs of five bullets don't fit on one page: the count is real, not 1.
    assert pages == len(reader.pages) >= 2
    # A job is never split across pages: each page holds whole jobs (employer + 5).
    for page in reader.pages:
        text = page.extract_text()
        assert text.count("hibajegyek") == 5 * text.count(job.employer)


def test_place_under_the_dates_employer_alone():
    # The author, 2026-11-10 (variant B): title, the employer alone under it in grey,
    # the place under the dates; "employer · place" was crowded.
    cv = sample_tailored()
    job = cv.experience[0]
    text = _text(_render(cv)[0])
    assert job.employer in text and job.place and job.place in text
    assert f"{job.employer} · {job.place}" not in text


def test_levels_without_brackets():
    # The author: the "( )" do not look good; a level reads like the languages' one.
    text = _text(_render()[0])
    assert "Linux – középszintű" in text
    assert "(középszintű)" not in text


def test_school_without_end_is_ongoing():
    # The author, 2026-11-11: MATE showed only "2023", as if it had ended; a school
    # with a start and no end is one the person still attends.
    cv = sample_tailored()
    cv.education[0].end = None
    assert "2018 – jelenleg" in _text(_render(cv)[0])
    assert "2018 – present" in _text(_render(cv, language="en")[0])


def test_finished_school_keeps_its_years():
    assert "2018 – 2022" in _text(_render()[0])


def test_languages_in_two_columns():
    # The author, 2026-11-11 (variant D): the language in bold on the left, the level
    # in grey in a column lined up with the dates, no "–" between them.
    text = _text(_render()[0])
    assert "angol B2" in text
    assert "angol – B2" not in text


def test_same_start_and_end_year_once():
    # A made-up CV, 2026-11-11: a project showed "2024 – 2024".
    cv = sample_tailored()
    cv.projects[0].start, cv.projects[0].end = "2024", "2024"
    text = _text(_render(cv)[0])
    assert "2024 – 2024" not in text and "2024" in text


def test_full_month_span_fits_on_one_line():
    # A made-up CV, 2026-11-11: "2019.07 – 2022.02" wrapped in the date column and
    # pushed the employer a line down.
    cv = sample_tailored()
    cv.experience[0].start, cv.experience[0].end = "2019-07", "2022-02"
    cv.experience[0].current = False
    for language, span in (("hu", "2019.07 – 2022.02"), ("en", "07/2019 – 02/2022")):
        pdf, _ = _render(cv, language=language)
        raw = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
        assert span in raw


def _links(pdf: bytes) -> list[str]:
    """The targets of the PDF's clickable links."""
    return [
        a.get_object()["/A"]["/URI"]
        for page in PdfReader(io.BytesIO(pdf)).pages
        for a in page.get("/Annots", [])
    ]


def test_portfolio_row_with_clickable_links():
    # 2026-11-11: work the person shows, picked per ad; a gallery, not only code.
    cv = sample_tailored()
    cv.portfolio = [
        PortfolioItem(
            name="Fotógaléria",
            url="www.example.hu/galeria/",
            description="Esküvői és portréfotók",
        )
    ]
    pdf, _ = _render(cv)
    text = _text(pdf)
    assert "PORTFÓLIÓ ÉS LINKEK" in text and "Fotógaléria" in text
    assert "Esküvői és portréfotók" in text
    assert "example.hu/galeria" in text and "www." not in text
    assert "https://www.example.hu/galeria/" in _links(pdf)


def test_english_portfolio_heading():
    cv = sample_tailored()
    cv.portfolio = [PortfolioItem(name="Blog", url="example.com", description=None)]
    assert "PORTFOLIO & LINKS" in _text(_render(cv, language="en")[0])


def test_no_portfolio_no_row():
    assert "PORTFÓLIÓ" not in _text(_render()[0])


def test_long_link_stays_on_one_page():
    cv = sample_tailored()
    cv.portfolio = [
        PortfolioItem(
            name="Blog", url="https://example.com/" + "a" * 100, description=None
        )
    ]
    assert _render(cv)[1] == 1


def test_project_link_is_clickable():
    cv = sample_tailored()
    cv.projects[0].url = "example.org/minta/honeypot"
    pdf, _ = _render(cv)
    assert "example.org/minta/honeypot" in _text(pdf)
    assert "https://example.org/minta/honeypot" in _links(pdf)


def test_href_adds_https_only_when_missing():
    assert href("github.com/szabo") == "https://github.com/szabo"
    assert href("http://example.hu") == "http://example.hu"
    assert href("https://example.hu/a") == "https://example.hu/a"


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://github.com/szabo", "github.com/szabo"),
        ("http://www.example.hu/galeria/", "example.hu/galeria"),
        ("behance.net/szabo", "behance.net/szabo"),
        ("https://www.example.com/", "example.com"),
        ("www.example.hu", "example.hu"),
        ("HTTPS://WWW.Example.hu/", "Example.hu"),
        ("Http://github.com/szabo", "github.com/szabo"),
    ],
)
def test_display_url(url, shown):
    assert display_url(url) == shown
