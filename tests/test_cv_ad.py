"""Tests for cv/ad.py: ad text check and CV language."""

from factories import ai_facts, sample_ad

from job_finder.cv.ad import ad_problem, cv_language, looks_hungarian


def good_facts():
    return ai_facts(key_tasks=["build features"], skills_required=["Python"])


# --- cv_language -------------------------------------------------------------


def test_hungarian_ad_is_hu():
    assert cv_language(sample_ad("hu")) == "hu"


def test_english_ad_is_en():
    assert cv_language(sample_ad("en")) == "en"


def test_hungarian_ad_asking_english_cv():
    text = sample_ad("hu") + " Angol nyelvű önéletrajzát várjuk."
    assert cv_language(text) == "en"


def test_english_ad_asking_hungarian_cv():
    text = sample_ad("en") + " Please send a magyar nyelvű önéletrajz."
    assert cv_language(text) == "hu"


def test_both_asked_english_wins():
    text = sample_ad("hu") + " Magyar nyelvű önéletrajz és English CV is welcome."
    assert cv_language(text) == "en"


def test_case_does_not_matter():
    assert cv_language(sample_ad("hu") + " Send your ENGLISH CV.") == "en"


# --- looks_hungarian ---------------------------------------------------------


def test_accents_count():
    assert looks_hungarian("őűáéíóöúü " + "x" * 20)


def test_plain_hungarian_words():
    assert looks_hungarian(
        "Keresunk valakit, aki tud a gepekkel dolgozni és hogy a csapat jo"
    )


def test_english_is_not():
    assert not looks_hungarian(sample_ad("en"))


# --- ad_problem --------------------------------------------------------------


def test_short_ad():
    assert ad_problem("x" * 599, good_facts()) == "cv.error.ad_short"


def test_no_facts():
    assert ad_problem(sample_ad("en"), None) == "cv.error.ad_unread"


def test_none_text_is_short():
    assert ad_problem(None, good_facts()) == "cv.error.ad_short"


def test_no_tasks():
    facts = ai_facts(skills_required=["Python"])
    assert ad_problem(sample_ad("en"), facts) == "cv.error.ad_vague"


def test_no_requirements():
    facts = ai_facts(key_tasks=["build features"])
    assert ad_problem(sample_ad("en"), facts) == "cv.error.ad_vague"


def test_education_unknown_is_no_requirement():
    facts = ai_facts(key_tasks=["x"], education_required="unknown")
    assert ad_problem(sample_ad("en"), facts) == "cv.error.ad_vague"


def test_education_degree_is_a_requirement():
    facts = ai_facts(key_tasks=["x"], education_required="degree")
    assert ad_problem(sample_ad("en"), facts) is None


def test_good_ad_is_none():
    assert ad_problem(sample_ad("en"), good_facts()) is None


def test_licence_alone_is_a_requirement():
    facts = ai_facts(
        key_tasks=["x"], qualifications_required=["B kategóriás jogosítvány"]
    )
    assert ad_problem(sample_ad("en"), facts) is None
