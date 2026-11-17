"""Every word the app says, from one catalogue per language (`strings/en.toml`,
`strings/hu.toml`, the same keys).

Keys are dotted (`feed.empty`); a plural is a table with `one` and `other`. Job ads are
never in here: they are shown as written. The language is the request's (Part 2): the
login middleware calls use_language() with the account's, and t() and the others read it,
so no caller passes it. The CLI and the worker never set it: English.
"""

import tomllib
from contextvars import ContextVar
from functools import cache
from pathlib import Path
from typing import Any

from markupsafe import Markup, escape

from job_finder.language import LANGUAGES, Language

__all__ = ["LANGUAGES", "Language"]

_DIR = Path(__file__).parent / "strings"
# Each request runs in its own copy of the context (Starlette's task and threadpool copy
# it), so one account's language never reaches another's request.
_language: ContextVar[Language] = ContextVar("language", default="en")


def current_language() -> Language:
    return _language.get()


def use_language(language: Language) -> None:
    """Speak `language` for the rest of this request (or test)."""
    _language.set(language)


@cache
def catalogue(language: Language = "en") -> dict[str, str]:
    """The catalogue as flat dotted keys, e.g. {"feed.empty": "That's all…"}."""
    with (_DIR / f"{language}.toml").open("rb") as file:
        return _flatten(tomllib.load(file))


def _flatten(table: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in table.items():
        if isinstance(value, dict):
            flat |= _flatten(value, f"{prefix}{key}.")
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def t(key: str, **values: object) -> str:
    """The text for `key` with its {placeholders} filled: plain text, for Python."""
    return catalogue(current_language())[key].format(**values)


def t_in(language: Language, key: str, /, **values: object) -> str:
    """t() in one given language, whatever the request's (the no-account pages)."""
    return catalogue(language)[key].format(**values)


def in_both(key: str) -> str:
    """The text for `key` in every language, Hungarian first, one per line: what a
    page with no account behind it says, e.g. "Nincs hozzáférés\nNot allowed".
    The texts it is used for have no {placeholders}."""
    return "\n".join(catalogue(language)[key] for language in LANGUAGES)


def tn(key: str, n: int, **values: object) -> str:
    """The plural form of `key` for `n` (`key.one` or `key.other`); {n} is filled."""
    return t(f"{key}.{'one' if n == 1 else 'other'}", n=n, **values)


def t_html(key: str, **values: object) -> Markup:
    """t() for templates: the text is escaped, and so is every value unless it is
    already Markup, so a template can put `<code>` into a sentence safely."""
    return escape(catalogue(current_language())[key]).format(**values)


def tn_html(key: str, n: int, **values: object) -> Markup:
    return t_html(f"{key}.{'one' if n == 1 else 'other'}", n=n, **values)


def js_strings() -> dict[str, str]:
    """The `js.*` texts without the prefix, for the scripts (base.html's #jf-strings)."""
    return {
        key.removeprefix("js."): text
        for key, text in catalogue(current_language()).items()
        if key.startswith("js.")
    }
