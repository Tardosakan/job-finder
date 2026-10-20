import ast
import sys
from pathlib import Path

import pytest

from job_finder.sources.base import Terms
from job_finder.sources.registry import (
    AdapterSpec,
    SourceConfigError,
    available,
    load_source_config,
)

ROOT = Path(__file__).resolve().parents[1]


def spec(name: str, *, forbidden: bool, settings: frozenset[str] = frozenset()):
    return AdapterSpec(
        name=name,
        display_name=name,
        terms=Terms("test", forbidden),
        build=lambda fetcher, cfg: None,  # type: ignore[arg-type,return-value]
        settings=settings,
    )


SPECS = {
    "profession": spec("profession", forbidden=True),
    "alerts": spec("alerts", forbidden=False, settings=frozenset({"folder"})),
}


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_profession_is_registered_as_forbidden():
    profession = available()["profession"]
    assert profession.display_name == "profession.hu"
    assert profession.terms.status == "forbidden by ÁSZF VI.1"
    assert profession.terms.forbidden is True
    assert profession.terms.url == "https://www.profession.hu/hu/ff/contract/10113"


def test_available_finds_adapters_in_a_package(tmp_path, monkeypatch):
    package = tmp_path / "fake_adapters"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "helpers.py").write_text("X = 1\n")
    (package / "inbox.py").write_text(
        "from job_finder.sources.base import Terms\n"
        "from job_finder.sources.registry import AdapterSpec\n"
        "ADAPTER = AdapterSpec('inbox', 'Inbox', Terms('own inbox', False),"
        " lambda f, c: None)\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        assert list(available("fake_adapters")) == ["inbox"]
    finally:
        for name in [m for m in sys.modules if m.startswith("fake_adapters")]:
            del sys.modules[name]


def test_missing_file_enables_nothing(tmp_path):
    assert load_source_config(tmp_path / "nope.toml", SPECS) == {}


def test_forbidden_adapter_off_without_enabled_true(tmp_path):
    path = write(tmp_path, "[sources.profession]\n[sources.alerts]\n")
    assert load_source_config(path, SPECS) == {"alerts": {}}


def test_enabled_true_turns_it_on(tmp_path):
    path = write(
        tmp_path,
        '[sources.profession]\nenabled = true\n[sources.alerts]\nenabled = false\nfolder = "Jobs"\n',
    )
    assert load_source_config(path, SPECS) == {"profession": {}}


def test_settings_are_passed_on(tmp_path):
    path = write(tmp_path, '[sources.alerts]\nfolder = "Jobs"\n')
    assert load_source_config(path, SPECS) == {"alerts": {"folder": "Jobs"}}


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("[sources.profesion]\nenabled = true\n", "profesion"),
        ('[sources.profession]\nenabled = "yes"\n', "enabled"),
        ("[sources.profession]\nenabled = true\nmax_pages = 3\n", "max_pages"),
        ("[source.profession]\nenabled = true\n", "source"),
        ("[sources.profession\n", "sources.toml"),
        ("sources = 1\n", "sources"),
    ],
)
def test_bad_config_is_an_error_naming_the_problem(tmp_path, text, named):
    path = write(tmp_path, text)
    with pytest.raises(SourceConfigError, match=named):
        load_source_config(path, SPECS)


def test_example_file_parses_with_profession_off():
    assert load_source_config(ROOT / "sources.example.toml", available()) == {}


def test_only_profession_modules_import_profession():
    allowed = {"profession.py", "profession_ad.py"}
    offenders = []
    for path in (ROOT / "src" / "job_finder").rglob("*.py"):
        if path.name in allowed and path.parent.name == "sources":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            if any(n.startswith("job_finder.sources.profession") for n in names):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
