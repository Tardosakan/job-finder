"""Keyword matching for Hungarian ads: whole words, stems with "*", false friends blanked out."""

import re
from collections.abc import Sequence

# A lowercase letter (or sentence punctuation) directly followed by a capitalised word:
# where profession.hu's ad text lost the separator between two list items.
_GLUE = re.compile(r"(?<=[a-záéíóöőúüű.;:!?)])(?=[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű])")


def unglue(text: str) -> str:
    """Split list items the site glued together: "feldolgozásaFirst" → "feldolgozása\\nFirst".

    Also splits CamelCase names ("PowerShell"), so search this alongside the original
    text, never instead of it. Uppercase runs ("MSSQL", "SQLServer") stay whole.
    """
    return _GLUE.sub("\n", text)


def term_pattern(term: str) -> re.Pattern[str]:
    """The regex for one preference term.

    Rules (tests/test_match.py has the table):
    - Case does not matter, accents do: "SENIOR" matches "senior", "halozat" is not "hálózat".
    - A term ending in "*" is a stem: it matches any word that starts with it
      ("hálózat*" → "hálózatüzemeltető").
    - Any other term matches a whole word only, optionally followed by a hyphenated
      suffix ("sql" → "SQL-t", but not "MSSQL" or "Python3" for "python").
    - A space inside a term matches any run of whitespace ("help desk" → "help   desk").
    - Everything else in the term is literal ("c++", ".net").
    - Word boundaries are lookarounds, (?<!\\w) before and (?!\\w) after, because \\b
      does not work next to "+" or ".".
    """
    stem = term.endswith("*")
    core = term[:-1] if stem else term
    body = re.escape(core).replace(r"\ ", r"\s+")
    if stem:
        body += r"\w*"
    else:
        body += r"(?:-\w+)?"
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def find_terms(
    text: str, terms: Sequence[str], *, unless: Sequence[str] = ()
) -> list[str]:
    """The terms (as written, without "*") found in text, in the order given, no repeats.

    Every match of an `unless` term is blanked out first, so "biztonság*" with
    unless=["biztonsági őr*"] skips a security guard but still finds "IT biztonsági".
    """
    text = text.casefold()
    for term in unless:
        if _needle(term) in text:
            text = term_pattern(term).sub(" ", text)
    found: list[str] = []
    for term in terms:
        name = term.removesuffix("*")
        if (
            name not in found
            and _needle(term) in text
            and term_pattern(term).search(text)
        ):
            found.append(name)
    return found


def _needle(term: str) -> str:
    """A piece every match of the term contains: its longest word, casefolded like the
    text. A plain substring test with it is ~17x cheaper than the regex, and most terms
    aren't in most ads (the R5 phone check: the Feed took 1.6 s on the Asus)."""
    return max(term.removesuffix("*").casefold().split(), key=len, default="")
