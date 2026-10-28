"""The line under the name on a tailored CV: the job applied for, in short."""

import re

MAX_LENGTH = 60

# "(m/f/d)", "(f/m/x)", "(m/w/d)", "(h/n)", "(f/m/d)"…: letters split by slashes.
_GENDER_TAG = re.compile(r"\(\s*[a-z]{1,2}(?:\s*/\s*[a-z]{1,2})+\s*\)", re.IGNORECASE)
# What follows the role: a city, "hybrid", a team. A hyphen counts only with spaces
# round it, so "full-stack" stays whole.
_TAIL = re.compile(r"\s+[-–—|]\s+|\s*[|,]\s*")


def short_title(title: str) -> str:
    """The ad's title without its gender tag and tail, at most MAX_LENGTH characters
    (cut at a word); "" when nothing is left."""
    text = _GENDER_TAG.sub(" ", title)
    text = _TAIL.split(text, maxsplit=1)[0]
    text = " ".join(text.split())
    if len(text) > MAX_LENGTH:
        text = text[: MAX_LENGTH + 1].rsplit(" ", 1)[0]
    return text.rstrip(" -–—|,.:;(")
