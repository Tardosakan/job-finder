import pytest

from job_finder.rank.ranker import Ranking, Reason
from job_finder.rank.report import (
    DecisionSnapshot,
    Mismatch,
    Report,
    default_thresholds,
    format_report,
    mismatches,
    snapshot_from_row,
)

TODAY_FP = "aaaaaaaaaaaa"


def snap(
    decision_id: int,
    swipe: str,
    score: int,
    *,
    hidden: bool = False,
    fingerprint: str = TODAY_FP,
) -> DecisionSnapshot:
    reasons = (Reason("hide", 0, "senior title: senior"),) if hidden else ()
    return DecisionSnapshot(
        decision_id=decision_id,
        posting_id=decision_id + 100,
        title=f"Job {decision_id}",
        swipe=swipe,  # type: ignore[arg-type]
        score=score,
        hidden=hidden,
        reasons=(*reasons, Reason("boost", score, "linux: linux")),
        facts_source="ai",
        fingerprint=fingerprint,
    )


def now(*snapshots: DecisionSnapshot, score: int = 0) -> dict[int, Ranking]:
    """Today's ranking for each snapshot's posting: the same score unless given."""
    return {s.posting_id: Ranking(score or s.score, False, ()) for s in snapshots}


def ids(mismatches: list[Mismatch]) -> list[int]:
    return [m.decision.decision_id for m in mismatches]


# --- mismatches(): the user's function ------------------------------------------


def test_rescue_listed_only_as_rescue():
    rescue = snap(1, "like", -5, hidden=True)  # low score too, but a rescue first
    report = mismatches([rescue], now(rescue), high=3, low=0)
    assert ids(report.rescues) == [1]
    assert report.high_passes == [] and report.low_likes == []


def test_high_pass_and_low_like_found():
    high_pass = snap(1, "pass", 3)
    low_like = snap(2, "like", 0)
    report = mismatches([high_pass, low_like], now(high_pass, low_like), high=3, low=0)
    assert ids(report.high_passes) == [1]  # score == high counts: ≥
    assert ids(report.low_likes) == [2]  # score == low counts: ≤
    assert report.rescues == []


def test_agreements_not_listed():
    decisions = [
        snap(1, "pass", 2),  # just below high
        snap(2, "like", 1),  # just above low
        snap(3, "pass", -4),  # low score, passed: the ranker was right
        snap(4, "like", 9),  # high score, liked: the ranker was right
        snap(5, "pass", 9, hidden=True),  # hidden and passed: agrees, whatever score
    ]
    report = mismatches(decisions, now(*decisions), high=3, low=0)
    assert report == Report(rescues=[], high_passes=[], low_likes=[])


def test_order_kept_within_a_section():
    decisions = [snap(3, "pass", 5), snap(1, "pass", 9), snap(2, "pass", 4)]
    report = mismatches(decisions, now(*decisions), high=3, low=0)
    assert ids(report.high_passes) == [3, 1, 2]


def test_current_ranking_attached():
    rescue = snap(1, "like", 0, hidden=True)
    report = mismatches([rescue], now(rescue, score=7), high=3, low=0)
    assert report.rescues[0].current == Ranking(7, False, ())
    assert report.rescues[0].decision is rescue


# --- default_thresholds() -------------------------------------------------------


def test_thresholds_default_to_quartiles():
    assert default_thresholds(list(range(9))) == (6, 2)  # 0..8: q3 = 6, q1 = 2


def test_thresholds_round_outwards_to_whole_scores():
    # Quartiles of 1..4 are 3.25 and 1.75: score ≥ 3.25 is score ≥ 4 for whole scores.
    assert default_thresholds([1, 2, 3, 4]) == (4, 1)


def test_thresholds_of_one_score():
    assert default_thresholds([5]) == (5, 5)


def test_thresholds_need_scores():
    with pytest.raises(ValueError):
        default_thresholds([])


# --- snapshot_from_row() --------------------------------------------------------


def test_snapshot_from_row_reads_reasons_json():
    row = {
        "id": 4,
        "posting_id": 12,
        "title": "Linux admin",
        "swipe": "like",
        "score": 2,
        "hidden": 1,
        "reasons": '[{"action": "hide", "points": 0, "text": "senior"}]',
        "facts_source": "card",
        "prefs_fingerprint": "abc",
    }
    s = snapshot_from_row(row)
    assert (s.decision_id, s.posting_id, s.swipe) == (4, 12, "like")
    assert s.title == "Linux admin"
    assert s.hidden is True and s.score == 2 and s.facts_source == "card"
    assert s.reasons == (Reason("hide", 0, "senior"),) and s.fingerprint == "abc"


# --- format_report() ------------------------------------------------------------


def test_rescues_listed_first():
    rescue, high_pass, low_like = (
        snap(1, "like", 0, hidden=True),
        snap(2, "pass", 9),
        snap(3, "like", -2),
    )
    report = Report(
        rescues=[Mismatch(rescue, Ranking(0, True, ()))],
        high_passes=[Mismatch(high_pass, Ranking(9, False, ()))],
        low_likes=[Mismatch(low_like, Ranking(-2, False, ()))],
    )
    text = "\n".join(format_report(report, fingerprint=TODAY_FP))
    assert text.index("Rescues") < text.index("High score, passed")
    assert text.index("High score, passed") < text.index("Low score, liked")
    assert text.index("#101") < text.index("#102") < text.index("#103")


def test_current_score_and_fingerprint_marker():
    old = snap(1, "pass", 5, fingerprint="bbbbbbbbbbbb")
    same = snap(2, "pass", 4)
    report = Report(
        rescues=[],
        high_passes=[
            Mismatch(old, Ranking(-1, False, ())),
            Mismatch(same, Ranking(4, True, ())),
        ],
        low_likes=[],
    )
    lines = format_report(report, fingerprint=TODAY_FP)
    old_line = next(line for line in lines if "#101" in line)
    same_line = next(line for line in lines if "#102" in line)
    assert "+5 → -1 *" in old_line and "[ai]" in old_line and "Job 1" in old_line
    assert "+4 → +4 hidden" in same_line and "*" not in same_line
    reasons = lines[lines.index(old_line) + 1]
    assert "+5 linux: linux" in reasons  # the reasons of the snapshot, not today's


def test_empty_section_says_none():
    lines = format_report(Report([], [], []), fingerprint=TODAY_FP)
    assert sum("none" in line for line in lines) == 3
