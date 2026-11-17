"""Is the ad text enough for a tailored CV, and in which language to write it.

Web-safe: standard library and `extract.facts` only, no AI.
"""

import re
from typing import Literal

from job_finder.extract.facts import Facts

# Case-folded phrases in which an ad asks for the CV in a language.
ASKS_ENGLISH: tuple[str, ...] = (
    "angol nyelvű önéletrajz",
    "angol nyelvű cv",
    "önéletrajzát angolul",
    "önéletrajz angolul",
    "cv in english",
    "english cv",
    "resume in english",
    "english-language cv",
)
ASKS_HUNGARIAN: tuple[str, ...] = (
    "magyar nyelvű önéletrajz",
    "önéletrajzát magyarul",
    "cv in hungarian",
    "hungarian cv",
)

MIN_AD_CHARS = 600
_HU_ONLY_LETTERS = "őűáéíóöúü"
_HU_WORDS = frozenset(
    {"és", "a", "az", "hogy", "vagy", "nem", "egy", "valamint", "munka", "feladatok"}
)
_WORD = re.compile(r"[^\W\d_]+")


def looks_hungarian(text: str) -> bool:
    """True when the text reads as Hungarian.

    Either at least 2 % of its letters are Hungarian-only (`őűáéíóöúü`), or at least
    3 different common Hungarian words appear as whole words.
    """
    folded = text.casefold()
    letters = sum(1 for c in folded if c.isalpha())
    if letters == 0:
        return False
    accented = sum(1 for c in folded if c in _HU_ONLY_LETTERS)
    if accented / letters >= 0.02:
        return True
    return len(_HU_WORDS.intersection(_WORD.findall(folded))) >= 3


def cv_language(ad_text: str) -> Literal["hu", "en"]:
    """The language to write the CV in: what the ad asks for, else the ad's own language.

    A request in the ad beats the ad's own language: an ad written in Hungarian that
    asks for an English CV gives "en", and an English ad that asks for a Hungarian CV
    gives "hu". Matching ignores case (`ASKS_ENGLISH` / `ASKS_HUNGARIAN` are case-folded
    phrases). If the ad asks for both, English wins. If it asks for neither, the answer
    is "hu" when `looks_hungarian()` says so, else "en".
    """
    text = ad_text.casefold()
    if any(phrase in text for phrase in ASKS_ENGLISH):
        return "en"
    if any(phrase in text for phrase in ASKS_HUNGARIAN):
        return "hu"
    return "hu" if looks_hungarian(ad_text) else "en"


def _has_requirement(facts: Facts) -> bool:
    return bool(
        facts.skills_required
        or facts.qualifications_required
        or facts.min_years_experience is not None
        or facts.education_required not in ("none", "unknown")
        or facts.languages
    )


def ad_problem(ad_text: str | None, facts: Facts | None) -> str | None:
    """The `cv.error.ad_*` key saying why the ad is not enough, or None when it is.

    Checked in order: too little text (`ad_short`, under 600 non-space characters),
    no facts read yet (`ad_unread`), no key tasks or no requirement at all (`ad_vague`).
    """
    if ad_text is None or len("".join(ad_text.split())) < MIN_AD_CHARS:
        return "cv.error.ad_short"
    if facts is None:
        return "cv.error.ad_unread"
    if not facts.key_tasks or not _has_requirement(facts):
        return "cv.error.ad_vague"
    return None
