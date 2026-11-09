"""The line under the name on a tailored CV: the job applied for, in short."""

import re

MAX_LENGTH = 60

# A bracketed group: a gender tag "(m/f/d)", or skills "(Java, Spring)". Gone whole, so
# no bracket is ever left open.
_BRACKETS = re.compile(r"\([^)]*\)?")
# What follows the role: a city, "hybrid", a team. A dash counts only with a space after
# it, so "full-stack" stays whole; a comma doesn't count ("C#, .NET Developer").
_TAIL = re.compile(r"(?:^|\s+)[-–—|]\s+|\s*\|\s*")


def short_title(title: str) -> str:
    """The ad's title without its bracketed groups and tail, at most MAX_LENGTH characters
    (cut at a word); "" when nothing is left."""
    text = _BRACKETS.sub(" ", title)
    text = _TAIL.split(text, maxsplit=1)[0]
    text = " ".join(text.split())
    if len(text) > MAX_LENGTH:
        text = text[: MAX_LENGTH + 1].rsplit(" ", 1)[0]
    return text.rstrip(" -–—|,.:;(")


def headline_for(written: str, ad_title: str) -> str:
    """The line under the name: the AI's line in the CV's language, cut like
    short_title(); when it is empty, the ad's own title, shortened."""
    return short_title(written) or short_title(ad_title)
