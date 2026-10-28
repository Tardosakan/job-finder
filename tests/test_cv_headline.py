from job_finder.cv.headline import short_title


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
