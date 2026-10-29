"""[profiles.*] in sources.toml: the boards a profile follows and where it wants jobs."""

from pathlib import Path

import pytest
from test_sources_cli import requested, settings, with_searches  # noqa: F401

from job_finder import cli
from job_finder.sources.base import Terms
from job_finder.sources.places import DEFAULT_RULE, PlaceRule
from job_finder.sources.registry import (
    AdapterSpec,
    Board,
    ProfileConfig,
    SourceConfigError,
    available,
    load_config,
    load_source_config,
)

ROOT = Path(__file__).resolve().parents[1]


def spec(name: str, settings: frozenset[str] = frozenset()) -> AdapterSpec:
    return AdapterSpec(
        name=name,
        display_name=name,
        terms=Terms("test", False),
        build=lambda fetcher, cfg: None,  # type: ignore[arg-type,return-value]
        settings=settings,
    )


BOARDS = frozenset({"boards"})
SPECS = {
    "email": spec("email", frozenset({"user"})),
    "lever": spec("lever", BOARDS),
    "greenhouse": spec("greenhouse", BOARDS),
}


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_no_profiles_table_means_defaults(tmp_path):
    config = load_config(write(tmp_path, '[sources.email]\nuser = "a@b"\n'), SPECS)
    assert config.sources == {"email": {"user": "a@b"}}
    assert config.profiles == {}


def test_profile_defaults_and_own_rule(tmp_path):
    path = write(
        tmp_path,
        '[profiles.default]\ncountries = ["HU", "AT"]\nremote_regions = ["EMEA"]\n',
    )
    rule = load_config(path, SPECS).profiles["default"].rule
    assert rule == PlaceRule(frozenset({"HU", "AT"}), ("EMEA",))
    path = write(tmp_path, "[profiles.default.follow]\n")
    assert load_config(path, SPECS).profiles["default"] == ProfileConfig(
        "default", DEFAULT_RULE, ()
    )


def test_follow_turns_the_ats_on(tmp_path):
    path = write(
        tmp_path,
        "[profiles.default.follow]\n"
        'lever = ["veeva", { board = "kinsta", company = "Kinsta" }]\n',
    )
    config = load_config(path, SPECS)
    follow = (Board("lever", "veeva", None), Board("lever", "kinsta", "Kinsta"))
    assert config.profiles["default"].follow == follow
    assert config.sources == {"lever": {"boards": tuple(sorted(follow))}}


def test_enabled_false_wins_over_follow(tmp_path):
    path = write(
        tmp_path,
        '[sources.lever]\nenabled = false\n[profiles.default.follow]\nlever = ["veeva"]\n',
    )
    assert load_config(path, SPECS).sources == {}


def test_boards_are_the_union_of_profiles(tmp_path):
    path = write(
        tmp_path,
        "[profiles.default.follow]\n"
        'lever = ["zocks", "veeva"]\n'
        "[profiles.grc.follow]\n"
        'lever = ["veeva", "aleph"]\n'
        'greenhouse = ["wolt"]\n',
    )
    config = load_config(path, SPECS)
    assert config.sources["lever"]["boards"] == (
        Board("lever", "aleph", None),
        Board("lever", "veeva", None),
        Board("lever", "zocks", None),
    )
    assert config.sources["greenhouse"]["boards"] == (
        Board("greenhouse", "wolt", None),
    )


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ('[profiles.default.follow]\nleverr = ["x"]\n', "leverr"),
        ('[profiles.default.follow]\nemail = ["x"]\n', "email"),  # not a board source
        ("[profiles.default.follow]\nlever = [3]\n", "lever"),
        ('[profiles.default.follow]\nlever = [{ name = "x" }]\n', "lever"),
        ('[profiles.default.follow]\nlever = [""]\n', "lever"),
        ('[profiles.default.follow]\nlever = "veeva"\n', "lever"),
        ('[profiles.default]\ncountries = ["hu"]\n', "hu"),
        ('[profiles.default]\ncountries = ["HUN"]\n', "HUN"),
        ('[profiles.default]\nremote_regions = "EU"\n', "remote_regions"),
        ("[profiles.default]\nregion = 1\n", "region"),
        ("profiles = 1\n", "profiles"),
        ('[sources.lever]\nboards = ["veeva"]\n', "follow"),  # boards live in profiles
    ],
)
def test_bad_board_entry_is_an_error(tmp_path, text, named):
    with pytest.raises(SourceConfigError, match=named):
        load_config(write(tmp_path, text), SPECS)


def test_load_source_config_is_the_sources_part(tmp_path):
    path = write(tmp_path, '[profiles.default.follow]\nlever = ["veeva"]\n')
    assert load_source_config(path, SPECS) == load_config(path, SPECS).sources


def test_example_file_parses():
    config = load_config(ROOT / "sources.example.toml", available())
    assert config.sources == {}


def test_unknown_profile_is_an_error(tmp_path, capsys, requested):  # noqa: F811
    s = with_searches(
        settings(tmp_path, "[profiles.grc]\ncountries = []\n"), capsys, "helpdesk"
    )
    assert cli.main(["collect", "--no-enrich"], settings=s) == 2
    err = capsys.readouterr().err
    assert "no profile named 'grc'" in err and "job-finder account add grc" in err
    assert requested == []


def test_a_board_followed_twice_is_read_once(tmp_path):
    path = write(
        tmp_path,
        "[profiles.default.follow]\n"
        'lever = ["veeva"]\n'
        "[profiles.grc.follow]\n"
        'lever = [{ board = "veeva", company = "Veeva" }]\n',
    )
    assert load_config(path, SPECS).sources["lever"]["boards"] == (
        Board("lever", "veeva", "Veeva"),
    )


def test_following_never_turns_on_a_forbidden_adapter(tmp_path):
    specs = {
        **SPECS,
        "lever": AdapterSpec(
            "lever", "lever", Terms("no", True), SPECS["lever"].build, BOARDS
        ),
    }
    path = write(tmp_path, '[profiles.default.follow]\nlever = ["veeva"]\n')
    assert load_config(path, specs).sources == {}
    path = write(
        tmp_path,
        '[sources.lever]\nenabled = true\n[profiles.default.follow]\nlever = ["veeva"]\n',
    )
    assert list(load_config(path, specs).sources) == ["lever"]


def test_profile_email_is_lower_cased(tmp_path):
    path = write(tmp_path, '[profiles.default]\nemail = "Teszt@Example.com"\n')
    assert load_config(path, SPECS).profiles["default"].email == "teszt@example.com"
    path = write(tmp_path, "[profiles.default]\n")
    assert load_config(path, SPECS).profiles["default"].email is None


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ('[profiles.default]\nemail = "x"\n', "email must be an address"),
        ("[profiles.default]\nemail = 3\n", "email must be an address"),
        (
            '[profiles.a]\nemail = "a@example.com"\n[profiles.b]\nemail = "A@example.com"\n',
            "email 'a@example.com' is also profiles.a's",
        ),
    ],
    ids=["no-at", "not-text", "twice"],
)
def test_bad_profile_email_is_an_error(tmp_path, text, named):
    with pytest.raises(SourceConfigError, match=named):
        load_config(write(tmp_path, text), SPECS)
