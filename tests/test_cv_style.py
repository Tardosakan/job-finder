from pathlib import Path

import pytest

from job_finder.cv.style import load_style, section_set_for


def test_defaults_without_file(tmp_path):
    style = load_style(tmp_path / "missing.toml")
    names = [s.name for s in style.section_sets]
    assert names == ["default", "academic"]
    default = style.section_sets[0]
    assert default.max_pages == 2
    assert default.sections[0] == "summary"
    assert "team player" in style.banned_phrases
    assert "kamatoztat" in style.banned_phrases  # the stem: "kamatoztatni", "-om"
    # The author, 2026-11-11: "egyre nagyobb felelősséget vállalni", "I don't really
    # like" it; it came back in nearly every goal.
    assert "felelősséget vállal" in style.banned_phrases
    assert "more responsibility" in style.banned_phrases
    assert "vezet" in style.lead_words


def test_file_extends_banned_and_adds_set(tmp_path):
    path = tmp_path / "cv-style.toml"
    path.write_text(
        'banned_phrases = ["synergy"]\n'
        'lead_words = ["koordinál"]\n'
        "[section_sets.academic]\n"
        'families = ["research"]\n'
        'sections = ["summary", "education"]\n'
        "max_pages = 4\n"
        "[section_sets.short]\n"
        "families = []\n"
        'sections = ["experience"]\n'
        "max_pages = 1\n",
        "utf-8",
    )
    style = load_style(path)
    assert "synergy" in style.banned_phrases
    assert "team player" in style.banned_phrases  # the defaults stay
    assert "koordinál" in style.lead_words
    by_name = {s.name: s for s in style.section_sets}
    assert list(by_name) == ["default", "academic", "short"]  # replaced in place
    assert by_name["academic"].max_pages == 4
    assert by_name["academic"].families == ("research",)
    assert by_name["short"].sections == ("experience",)


def test_bad_file_names_key(tmp_path):
    path = tmp_path / "cv-style.toml"
    path.write_text('[section_sets.default]\nmax_pages = "two"\n', "utf-8")
    with pytest.raises(ValueError, match="section_sets.default.max_pages"):
        load_style(path)
    path.write_text("banned_phrases = 3\n", "utf-8")
    with pytest.raises(ValueError, match="banned_phrases"):
        load_style(path)
    path.write_text('[section_sets.x]\nsections = ["hobbies"]\n', "utf-8")
    with pytest.raises(ValueError, match="section_sets.x.sections"):
        load_style(path)


def test_section_set_for_family(tmp_path):
    path = tmp_path / "cv-style.toml"
    path.write_text('[section_sets.academic]\nfamilies = ["research"]\n', "utf-8")
    style = load_style(path)
    assert section_set_for(style, "research").name == "academic"
    assert section_set_for(style, "sysadmin").name == "default"
    assert section_set_for(style, None).name == "default"
    # the academic set keeps its default sections and pages when the file omits them
    assert section_set_for(style, "research").max_pages == 3


def test_example_file_is_the_defaults(tmp_path):
    example = Path(__file__).parents[1] / "cv-style.example.toml"
    assert load_style(example) == load_style(tmp_path / "missing.toml")


def test_portfolio_comes_right_after_projects():
    # 2026-11-11: the new "Portfólió és linkek" row sits after the projects.
    for sections in load_style(Path("/nonexistent")).section_sets:
        order = list(sections.sections)
        assert order.index("portfolio") == order.index("projects") + 1


def test_section_set_for_field(tmp_path):
    # The job list's field (the AI no longer sorts ads into families): families first.
    path = tmp_path / "cv-style.toml"
    path.write_text(
        '[section_sets.academic]\nfamilies = ["research"]\nfields = ["education"]\n',
        "utf-8",
    )
    style = load_style(path)
    assert section_set_for(style, None, "education").name == "academic"
    assert section_set_for(style, "research", "it").name == "academic"
    assert section_set_for(style, None, "it").name == "default"
    assert section_set_for(style, None).name == "default"


def test_section_set_fields_must_be_strings(tmp_path):
    path = tmp_path / "cv-style.toml"
    path.write_text("[section_sets.academic]\nfields = [1]\n", "utf-8")
    with pytest.raises(ValueError, match="section_sets.academic.fields"):
        load_style(path)
