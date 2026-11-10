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


# Words that mark a job title as English; a Hungarian title keeps "IT" or "support"
# but has a Hungarian word beside it ("IT support munkatárs" has "á").
_ENGLISH_JOB_WORDS = frozenset(
    [
        "specialist",
        "engineer",
        "manager",
        "support",
        "developer",
        "analyst",
        "assistant",
        "administrator",
        "technician",
        "consultant",
        "officer",
        "coordinator",
        "representative",
        "agent",
        "operator",
        "associate",
        "executive",
        "designer",
        "tester",
        "architect",
    ]
)
_HU_LETTERS = frozenset("áéíóöőúüű")


def looks_english(title: str) -> bool:
    """True for an English job title ("Application Support Specialist"): a typical
    English job word and no Hungarian-only letter. A Hungarian title without accents
    ("Rendszergazda") has no English job word, so it is not English."""
    folded = title.casefold()
    if any(c in _HU_LETTERS for c in folded):
        return False
    return any(word in _ENGLISH_JOB_WORDS for word in folded.split())
