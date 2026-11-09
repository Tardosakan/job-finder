from datetime import datetime, timedelta

import pytest
from factories import card, sample_tailored

from job_finder.cv.paths import BadPath
from job_finder.cv.tailored import Stretch
from job_finder.db.accounts import add_account
from job_finder.db.decisions import add_decision, undo_last
from job_finder.db.postings import upsert_cards
from job_finder.db.tailored import (
    account_tailored,
    confirm,
    edit_tailored,
    expire,
    get_tailored,
    remove_tailored_item,
    save_tailored,
    send,
    set_status,
    tailored_for_decision,
    tailored_pdf,
)
from job_finder.rank.ranker import Ranking

NOW = datetime(2026, 10, 28, 9, 0).astimezone()
RANKING = Ranking(score=1, hidden=False, reasons=())


@pytest.fixture
def world(db):
    """Two accounts; account a has liked postings 1..5."""
    a, b = add_account(db, "a").id, add_account(db, "b").id
    upsert_cards(db, [card(n) for n in range(1, 6)], seen_on=NOW.date(), run_id=None)
    return a, b


def _like(db, profile_id: int, posting_id: int) -> int:
    return add_decision(
        db, profile_id, posting_id, "like", RANKING, "ai", "abc123", at=NOW
    )


def _save(
    db, profile_id: int, decision_id: int, *, pdf: bytes | None = b"%PDF-x", at=NOW
) -> int:
    return save_tailored(
        db,
        profile_id,
        decision_id,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=sample_tailored(),
        problems=[],
        pdf=pdf,
        pages=1,
        at=at,
    )


def test_save_replaces_decision_row(db, world):
    a, _ = world
    decision = _like(db, a, 1)
    _save(db, a, decision)
    second = _save(db, a, decision, pdf=None)
    assert db.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 1
    stored = tailored_for_decision(db, a, decision)
    assert stored is not None and stored.id == second
    assert (stored.status, stored.has_pdf, stored.cv) == (
        "draft",
        False,
        sample_tailored(),
    )
    assert account_tailored(db, a) == {decision: stored}


def test_other_account_gets_none(db, world):
    a, b = world
    tailored_id = _save(db, a, _like(db, a, 1))
    assert get_tailored(db, b, tailored_id) is None
    assert edit_tailored(db, b, tailored_id, "summary", "x") is None
    assert remove_tailored_item(db, b, tailored_id, "projects[0]") is None
    assert confirm(db, b, tailored_id, "summary") is None
    assert tailored_pdf(db, b, tailored_id) is None
    assert account_tailored(db, b) == {}
    unchanged = get_tailored(db, a, tailored_id)
    assert unchanged is not None and unchanged.cv == sample_tailored()


def test_edit_clears_pdf_and_confirm(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    confirmed = confirm(db, a, tailored_id, "experience[0].bullets")
    assert confirmed is not None
    assert confirmed.confirmed == ["experience[0].bullets"]
    assert confirmed.has_pdf and confirmed.pages == 1

    edited = edit_tailored(db, a, tailored_id, "experience[0].bullets", ["Új pont"])
    assert edited is not None
    assert edited.cv.experience[0].bullets == ["Új pont"]
    assert edited.confirmed == []
    assert (edited.has_pdf, edited.pages) == (False, None)

    summary = edit_tailored(db, a, tailored_id, "summary", "Új összefoglaló")
    assert summary is not None and summary.cv.summary == "Új összefoglaló"
    with pytest.raises(BadPath):
        confirm(db, a, tailored_id, "experience[9].bullets")


def test_fact_path_refused(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    with pytest.raises(BadPath, match="cv.error.fact_field"):
        edit_tailored(db, a, tailored_id, "experience[0].employer", "Más Kft.")
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and stored.cv == sample_tailored()


def test_remove_shifts_confirmed(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    for path in ("skills[0].name", "skills[1].name", "skills[2].name", "summary"):
        confirm(db, a, tailored_id, path)
    removed = remove_tailored_item(db, a, tailored_id, "skills[1]")
    assert removed is not None
    assert [s.name for s in removed.cv.skills] == ["Linux", "Docker"]
    assert removed.confirmed == ["skills[0].name", "skills[1].name", "summary"]
    assert not removed.has_pdf


def test_pdf_only_when_approved(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    assert tailored_pdf(db, a, tailored_id) is None
    set_status(db, tailored_id, "approved", at=NOW)
    assert tailored_pdf(db, a, tailored_id) == b"%PDF-x"
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.approved_at) == (
        "approved",
        NOW.isoformat(timespec="seconds"),
    )


def test_set_status_keeps_what_it_is_not_given(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    set_status(db, tailored_id, "rendering", at=NOW)
    set_status(
        db,
        tailored_id,
        "draft",
        at=NOW,
        problems=["cv.problem.pages"],
        pdf=b"%PDF-2",
        pages=3,
    )
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.problems, stored.pages, stored.has_pdf) == (
        "draft",
        ["cv.problem.pages"],
        3,
        True,
    )


def test_edit_only_on_draft(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    set_status(db, tailored_id, "approved", at=NOW)
    edited = edit_tailored(db, a, tailored_id, "summary", "Más")
    assert edited is not None and edited.cv.summary == sample_tailored().summary
    assert tailored_pdf(db, a, tailored_id) == b"%PDF-x"


def test_send_keeps_text_drops_pdf(db, world):
    a, _ = world
    decision = _like(db, a, 1)
    tailored_id = _save(db, a, decision)
    set_status(db, tailored_id, "approved", at=NOW)
    send(db, a, decision, at=NOW)
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.has_pdf, stored.sent_at) == (
        "sent",
        False,
        NOW.isoformat(timespec="seconds"),
    )
    assert stored.cv == sample_tailored()


def test_send_deletes_draft(db, world):
    a, b = world
    decision = _like(db, a, 1)
    other = _like(db, b, 1)
    _save(db, a, decision)
    kept = _save(db, b, other)
    send(db, a, decision, at=NOW)
    assert tailored_for_decision(db, a, decision) is None
    assert get_tailored(db, b, kept) is not None


def test_expire_closed_unseen_and_old(db, world):
    a, _ = world
    today = NOW.date()
    db.execute("UPDATE postings SET closed_at = ? WHERE id = 1", (today.isoformat(),))
    db.execute(
        "UPDATE postings SET last_seen = ? WHERE id = 2",
        ((today - timedelta(days=8)).isoformat(),),
    )
    ids = {}
    for posting in (1, 2, 3, 4, 5):
        ids[posting] = _save(db, a, _like(db, a, posting))
    db.execute(
        "UPDATE tailored_cvs SET created_at = ? WHERE id = ?",
        ((NOW - timedelta(days=31)).isoformat(timespec="seconds"), ids[3]),
    )
    # a sent CV is kept however old
    set_status(db, ids[5], "approved", at=NOW)
    send(
        db,
        a,
        db.execute(
            "SELECT decision_id FROM tailored_cvs WHERE id = ?", (ids[5],)
        ).fetchone()[0],
        at=NOW,
    )
    db.execute(
        "UPDATE tailored_cvs SET created_at = ? WHERE id = ?",
        ((NOW - timedelta(days=40)).isoformat(timespec="seconds"), ids[5]),
    )

    assert expire(db, now=NOW) == 3
    left = {r[0] for r in db.execute("SELECT id FROM tailored_cvs")}
    assert left == {ids[4], ids[5]}


def test_undo_like_deletes_tailored(db, world):
    a, _ = world
    decision = _like(db, a, 1)
    _save(db, a, decision)
    assert undo_last(db, a, decision)
    assert db.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 0


def test_stretch_cannot_be_removed(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    with pytest.raises(BadPath, match="cv.error.fact_field"):
        remove_tailored_item(db, a, tailored_id, "stretches[0]")
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and len(stored.cv.stretches) == 1


def test_edit_drops_confirmations_under_the_path(db, world):
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))
    for path in ("experience[0].bullets[1]", "skills[0].name", "summary"):
        confirm(db, a, tailored_id, path)
    edited = edit_tailored(
        db, a, tailored_id, "experience[0].bullets", ["Egy", "Kettő"]
    )
    assert edited is not None
    assert edited.confirmed == ["skills[0].name", "summary"]


def _save_cv(db, profile_id: int, decision_id: int, cv) -> int:
    return save_tailored(
        db,
        profile_id,
        decision_id,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=cv,
        problems=[],
        pdf=None,
        pages=1,
        at=NOW,
    )


def _two_jobs():
    cv = sample_tailored()
    second = cv.experience[0].model_copy(update={"bullets": ["Második munka"]})
    cv.experience.append(second)
    cv.stretches = [Stretch(path="experience[1].bullets[0]", before="Valami")]
    return cv


def test_remove_shifts_stretches(db, world):
    # Review I2: the stretch on the second job follows it to experience[0].
    a, _ = world
    tailored_id = _save_cv(db, a, _like(db, a, 1), _two_jobs())
    removed = remove_tailored_item(db, a, tailored_id, "experience[0]")
    assert removed is not None
    assert [s.path for s in removed.cv.stretches] == ["experience[0].bullets[0]"]


def test_remove_drops_stretches_inside(db, world):
    a, _ = world
    tailored_id = _save_cv(db, a, _like(db, a, 1), _two_jobs())
    removed = remove_tailored_item(db, a, tailored_id, "experience[1]")
    assert removed is not None
    assert removed.cv.stretches == []


def test_edit_lifts_line_stretches_to_the_field(db, world):
    # A bullets edit renumbers lines, so a line's stretch covers the whole field.
    a, _ = world
    tailored_id = _save(db, a, _like(db, a, 1))  # stretch on experience[0].bullets[1]
    edited = edit_tailored(
        db, a, tailored_id, "experience[0].bullets", ["Gépeket telepítettem"]
    )
    assert edited is not None
    assert [s.path for s in edited.cv.stretches] == ["experience[0].bullets"]


def test_expire_keeps_a_cv_whose_repost_is_seen(db, world):
    # Review I4: the liked posting stopped moving when it became a duplicate.
    a, _ = world
    old = (NOW.date() - timedelta(days=8)).isoformat()
    db.execute("UPDATE postings SET last_seen = ? WHERE id = 1", (old,))
    db.execute("UPDATE postings SET duplicate_of = 1 WHERE id = 2")
    kept = _save(db, a, _like(db, a, 1))
    assert expire(db, now=NOW) == 0
    assert get_tailored(db, a, kept) is not None
    db.execute("UPDATE postings SET last_seen = ? WHERE id = 2", (old,))
    assert expire(db, now=NOW) == 1


def test_job_live(db, world):
    from job_finder.db.tailored import job_live

    assert job_live(db, 1, now=NOW)
    db.execute(
        "UPDATE postings SET closed_at = ? WHERE id = 1", (NOW.date().isoformat(),)
    )
    assert not job_live(db, 1, now=NOW)
