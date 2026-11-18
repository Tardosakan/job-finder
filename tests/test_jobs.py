"""The built-in job list and its matching (docs/superpowers/plans/2026-11-18-job-list.md)."""

import re
from collections import Counter

import pytest

from job_finder.db.searches import MAX_KEYWORD_CHARS, plain_keyword
from job_finder.geo import fold
from job_finder.jobs import (
    GENERIC_WORDS,
    job_name,
    jobs_in,
    load_jobs,
    match_text,
    matches,
    search_keywords,
    suggest,
)

ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _names(entry):
    return [entry.hu, entry.en, *entry.also]


def test_list_is_well_formed():
    jobs = load_jobs()
    assert 300 <= len(jobs) <= 450
    for job_id, entry in jobs.items():
        assert job_id == entry.id and ID.match(job_id), job_id
        assert entry.hu.strip() and entry.en.strip(), job_id
        for name in _names(entry):
            assert plain_keyword(fold(name)) or plain_keyword(name.casefold()), name
            assert len(name) <= MAX_KEYWORD_CHARS, name
            assert fold(name) not in GENERIC_WORDS, name
    fields = Counter(e.field for e in jobs.values())
    assert sum(1 for n in fields.values() if n >= 10) >= 10, fields


def test_hungarian_endings_match():
    sysadmin = load_jobs()["system-administrator"]
    assert matches(sysadmin, "Rendszergazdát keresünk")
    assert matches(sysadmin, "rendszergazdai munkakör")
    assert matches(sysadmin, "RENDSZERGAZDA")
    assert not matches(sysadmin, "rendszer üzemeltetés")


def test_any_of_the_texts_may_match():
    sysadmin = load_jobs()["system-administrator"]
    assert matches(sysadmin, "Kolléga", "rendszergazda")
    assert not matches(sysadmin, "", "")


def test_multi_word_names_need_every_word():
    support = load_jobs()["it-support"]
    assert matches(support, "IT support munkatárs")
    assert not matches(support, "support")


def test_generic_word_alone_matches_nothing():
    assert match_text("Munkatárs") == []
    assert match_text("Assistant") == []
    assert match_text("Operations") == []


def test_it_operations_is_a_sysadmin_not_a_manager():
    # The live job list move matched "IT operations" to "operations manager" too.
    ids = [e.id for e in match_text("system administration / IT operations")]
    assert "system-administrator" in ids
    assert "operations-manager" not in ids


def test_suggest_prefix_any_language_and_accents():
    assert suggest("rendsz")[0].id == "system-administrator"
    assert "system-administrator" in [e.id for e in suggest("syst")]
    assert "accountant" in [e.id for e in suggest("konyvel")]
    assert suggest("") == []
    assert len(suggest("a", limit=8)) <= 8


def test_search_keywords_distinct_and_normalised():
    for entry in load_jobs().values():
        keywords = search_keywords(entry)
        assert len(keywords) == len(set(keywords))
        assert all(k == " ".join(k.split()).casefold() for k in keywords)
    assert "rendszergazda" in search_keywords(load_jobs()["system-administrator"])


def test_job_name_by_language():
    sysadmin = load_jobs()["system-administrator"]
    assert job_name(sysadmin, "hu") == "rendszergazda"
    assert job_name(sysadmin, "en") == "system administrator"


def test_short_words_do_not_catch_other_jobs():
    # A name word of 4+ letters takes endings: it must not start other common words.
    assert "video-editor" not in [e.id for e in match_text("Vágóhídi munkatárs")]
    assert "process-improvement" not in [
        e.id for e in match_text("Leányvállalat vezető")
    ]
    assert "paramedic" not in [e.id for e in match_text("Mentor program")]


def test_jobs_in_agrees_with_matches():
    # The feed's fast path gives what matches() gives, for every list job.
    ids = list(load_jobs())
    titles = [
        "Rendszergazdát keresünk",
        "RENDSZERGAZDA (Linux)",
        "Senior IT support munkatárs",
        "Könyvelő / bérszámfejtő",
        "Munkatárs",
        "rendszer üzemeltetés",
        "Hálózati rendszergazda",
        "Pék",
        "Péksütemény eladó",
    ]
    for title in titles:
        fast = [e.id for e in jobs_in(ids, title)]
        slow = [e.id for e in load_jobs().values() if matches(e, title)]
        assert fast == slow, title


@pytest.mark.parametrize(
    ("title", "not_this"),
    [
        # Common words in Hungarian titles that once matched a job by a loose name.
        ("Pénztáros (6 órás)", "goldsmith"),
        ("Takarító 4 órás munkaidőben", "goldsmith"),
        ("Windows Server üzemeltető", "waiter"),
        ("Salesforce fejlesztő", "sales-representative"),
        ("Szabolcs megyei raktáros", "seamstress"),
        ("Remote Java developer", "home-office-job"),
        ("Pilot projekt vezető", "pilot"),
        ("JavaScript fejlesztő", "java-developer"),
    ],
)
def test_loose_words_match_no_job(title, not_this):
    assert not_this not in [e.id for e in match_text(title)]


def test_java_still_matches_java():
    assert "java-developer" in [e.id for e in match_text("Senior Java fejlesztő")]
    assert "pilot" in [e.id for e in match_text("Airline pilot (B737)")]
