from factories import sample_cv, sample_tailor_answer

from job_finder.cv.headline import headline_for, short_title
from job_finder.cv.tailored import TailoredCV, build_tailored


def test_drops_gender_tag():
    assert short_title("Junior SOC Analyst (m/f/d)") == "Junior SOC Analyst"


def test_drops_city_after_dash():
    assert short_title("IT Support Specialist - Budapest") == "IT Support Specialist"


def test_drops_tail_after_bar():
    assert short_title("Helpdesk munkatárs | hibrid") == "Helpdesk munkatárs"


def test_drops_tag_and_en_dash_tail():
    assert short_title("Rendszergazda (f/m/x) – Budaörs, hybrid") == "Rendszergazda"


def test_all_tail_is_empty():
    assert short_title("(m/f/d)") == ""


def test_long_title_cut_at_a_word():
    title = "Junior information security analyst " * 4  # about 150 characters
    short = short_title(title)
    assert len(short) <= 60
    assert title.startswith(short)
    assert title[len(short)] == " "  # cut between words
    assert short[-1].isalnum()


def test_squeezes_spaces():
    assert short_title("  Junior   GRC  ") == "Junior GRC"


def test_skills_in_brackets_go_whole():
    assert short_title("Backend fejlesztő (Java, Spring)") == "Backend fejlesztő"


def test_comma_in_the_role_stays():
    assert short_title("C#, .NET Developer") == "C#, .NET Developer"


def test_title_that_is_all_tail_is_empty():
    assert short_title("- Budapest") == ""


def test_headline_for_prefers_written():
    assert (
        headline_for(
            "Alkalmazástámogatási specialista", "Application Support Specialist"
        )
        == "Alkalmazástámogatási specialista"
    )


def test_headline_for_falls_back_to_ad_title():
    assert (
        headline_for("", "Application Support Specialist (m/f)")
        == "Application Support Specialist"
    )
    assert headline_for("   ", "Rendszergazda - Budapest") == "Rendszergazda"


def test_headline_for_cuts_a_long_written_line():
    written = "Informatikai rendszerüzemeltetési és felhasználótámogatási " * 2
    short = headline_for(written, "Rendszergazda")
    assert len(short) <= 60
    assert written.startswith(short) and written[len(short)] == " "


def test_build_tailored_keeps_the_headline():
    answer = sample_tailor_answer().model_copy(
        update={"headline": "Alkalmazástámogatási specialista"}
    )
    cv, _ = build_tailored(answer, sample_cv())
    assert cv.headline == "Alkalmazástámogatási specialista"


def test_old_tailored_row_loads_without_headline():
    cv, _ = build_tailored(sample_tailor_answer(), sample_cv())
    data = cv.model_dump()
    del data["headline"]
    assert TailoredCV.model_validate(data).headline == ""


def test_looks_english():
    from job_finder.cv.headline import looks_english

    assert looks_english("Application Support Specialist")
    assert looks_english("Junior IT Support Engineer")
    # Hungarian titles, with or without accents, and mixed ones with Hungarian words.
    assert not looks_english("Alkalmazástámogatási specialista")
    assert not looks_english("Rendszergazda")
    assert not looks_english("IT support és ügyfélszolgálati munkatárs")
    assert not looks_english("")
