"""The strings catalogue: every word the app says comes from web/strings/en.toml."""

import re
import string
from pathlib import Path

import pytest
from markupsafe import Markup

from job_finder import web
from job_finder.web.strings import catalogue, js_strings, t, t_html, tn

WEB = Path(web.__file__).parent
TEMPLATES = sorted((WEB / "templates").glob("*.html"))
SCRIPTS = sorted((WEB / "static").glob("*.js"))
PYTHON = sorted(WEB.glob("*.py"))

# t("feed.empty.title"), tn("requirements.at_least_years", n), jfText("offline") and
# jfTextN("to_decide", n) in JS.
CALL = re.compile(r"""\b(?:t|tn|t_html|tn_html)\(\s*["']([\w.]+)["']""")
# t_in("hu", "offline.title") and t_in(language, "offline.title"): the key is second.
T_IN_CALL = re.compile(r"""\bt_in\(\s*[\w"']+\s*,\s*["']([\w.]+)["']""")
JS_CALL = re.compile(r"""\bjfTextN?\(\s*["']([\w.]+)["']""")
# Keys kept in dicts (display.py's _WORK_MODES…): any dotted literal in Python.
DOTTED = re.compile(r"""["']([a-z_]+(?:\.[a-z_0-9]+)+)["']""")
PLURAL = re.compile(r"\.(one|other)$")


def _read(paths: list[Path]) -> str:
    return "\n".join(path.read_text() for path in paths)


def _used_keys() -> set[str]:
    code = _read(TEMPLATES + PYTHON)
    keys = set(CALL.findall(code)) | set(T_IN_CALL.findall(code))
    keys |= set(DOTTED.findall(_read(PYTHON)))
    return keys | {f"js.{key}" for key in JS_CALL.findall(_read(SCRIPTS))}


def test_every_key_in_use_is_in_the_catalogue():
    known = {PLURAL.sub("", key) for key in catalogue()}
    code = _read(TEMPLATES + PYTHON)
    called = set(CALL.findall(code)) | set(T_IN_CALL.findall(code))
    called |= {f"js.{key}" for key in JS_CALL.findall(_read(SCRIPTS))}
    assert called, "the scan found no calls: the pattern is broken"
    assert sorted(called - known) == []


def test_every_catalogue_key_is_used():
    used = _used_keys()
    unused = [key for key in catalogue() if PLURAL.sub("", key) not in used]
    assert unused == []


def test_plurals_have_both_forms():
    keys = set(catalogue())
    for key in keys:
        if match := PLURAL.search(key):
            other = "one" if match.group(1) == "other" else "other"
            assert PLURAL.sub(f".{other}", key) in keys


# Text a person reads, in a template, outside {{ }}: a string left behind.
_NON_TEXT = re.compile(
    r"{#.*?#}|{%.*?%}|{{.*?}}|<style.*?</style>|<script.*?</script>|&\w+;", re.DOTALL
)
_READ_ATTRS = re.compile(
    r"""\b(?:aria-label|title|alt|placeholder)="((?:{{.*?}}|[^"{])*)\""""
)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda p: p.name)
def test_templates_have_no_words_of_their_own(template: Path):
    source = template.read_text()
    for value in _READ_ATTRS.findall(source):
        assert not re.search(r"[^\W\d_]", _NON_TEXT.sub("", value)), value
    text = re.sub(r"<[^>]*>", " ", _NON_TEXT.sub(" ", source))
    words = re.findall(r"[^\W\d_]{2,}", text)
    assert words == [], f"{template.name}: move these into en.toml: {words}"


def test_scripts_have_no_sentences_of_their_own():
    # A quoted literal starting like a sentence: "Couldn't save", `Applied on …`.
    sentence = re.compile(r"""["'`][A-Z][a-z']+ [a-z]""")
    for script in SCRIPTS:
        code = "\n".join(
            line
            for line in script.read_text().splitlines()
            if not line.lstrip().startswith("//")
        )
        assert not sentence.search(code), script.name


def test_app_errors_come_from_the_catalogue():
    source = (WEB / "app.py").read_text()
    assert not re.search(r"""(HTTPException\(\d+, |PlainTextResponse\()["']""", source)


def test_t_fills_placeholders_and_tn_picks_the_form():
    assert t("feed.empty.next_today", time="07:00") == "New jobs today by about 07:00"
    assert tn("requirements.at_least_years", 1) == "At least 1 year"
    assert tn("requirements.at_least_years", 4) == "At least 4 years"


def test_t_html_escapes_values_but_keeps_markup():
    command = Markup("<code>job-finder init</code>")
    assert "<code>job-finder init</code>" in t_html("feed.no_profile", command=command)
    sneaky = t_html("detail.open_ad", site="<b>x</b>")
    assert "<b>" not in sneaky and "&lt;b&gt;" in sneaky


def test_js_strings_are_the_js_table_without_its_prefix():
    texts = js_strings()
    assert texts["offline"] == catalogue()["js.offline"]
    assert not any(key.startswith("js.") for key in texts)
    assert len(texts) == sum(key.startswith("js.") for key in catalogue())


# Part 2: the Hungarian catalogue has the same keys and placeholders as the English.


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_hu_has_exactly_the_keys_of_en():
    assert catalogue("hu").keys() == catalogue("en").keys()


@pytest.mark.parametrize("key", sorted(catalogue("en")))
def test_hu_has_the_same_placeholders(key):
    assert _placeholders(catalogue("hu")[key]) == _placeholders(catalogue("en")[key])


def test_hu_day_and_month_names_count():
    assert len(catalogue("hu")["time.weekdays"].split()) == 7
    assert len(catalogue("hu")["time.months"].split()) == 12
