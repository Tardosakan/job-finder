"""The mismatch report: swipes where the user and the ranker disagreed.

`job-finder swipes --mismatches` prints it so the user can tune
`my-preferences.toml` by hand. Nothing here changes a weight.
"""

import json
import math
import sqlite3
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from job_finder.db.decisions import Swipe
from job_finder.rank.ranker import Ranking, Reason


@dataclass(frozen=True)
class DecisionSnapshot:
    """One swipe and the ranking the user was shown at that moment."""

    decision_id: int
    posting_id: int
    title: str
    swipe: Swipe
    score: int
    hidden: bool
    reasons: tuple[Reason, ...]
    facts_source: Literal["ai", "card"]
    fingerprint: str  # prefs_fingerprint() when the swipe was made


@dataclass(frozen=True)
class Mismatch:
    decision: DecisionSnapshot
    current: Ranking  # the same posting ranked with today's preferences


@dataclass(frozen=True)
class Report:
    rescues: list[Mismatch]  # liked although a rule hid it: the strongest signal
    high_passes: list[Mismatch]  # passed with a score >= high
    low_likes: list[Mismatch]  # liked, not hidden, with a score <= low


def snapshot_from_row(row: sqlite3.Row | Mapping[str, Any]) -> DecisionSnapshot:
    """row is an `all_decisions()` row: a decision plus the posting's title."""
    return DecisionSnapshot(
        decision_id=row["id"],
        posting_id=row["posting_id"],
        title=row["title"],
        swipe=row["swipe"],
        score=row["score"],
        hidden=bool(row["hidden"]),
        reasons=tuple(Reason(**r) for r in json.loads(row["reasons"])),
        facts_source=row["facts_source"],
        fingerprint=row["prefs_fingerprint"],
    )


def default_thresholds(scores: Sequence[int]) -> tuple[int, int]:
    """(high, low): the 75th and 25th percentile of the snapshot scores.

    Scores are whole numbers, so `score >= 3.25` is `score >= 4`: high rounds up and
    low rounds down, which keeps exactly the scores the quartiles would.
    """
    if not scores:
        raise ValueError("no scores to take quartiles of")
    if len(scores) == 1:  # statistics.quantiles needs two points before Python 3.13
        return scores[0], scores[0]
    low, _, high = statistics.quantiles(scores, n=4, method="inclusive")
    return math.ceil(high), math.floor(low)


def mismatches(
    decisions: Sequence[DecisionSnapshot],
    current_rankings: Mapping[int, Ranking],
    *,
    high: int,
    low: int,
) -> Report:
    """Sort each decision into rescues, high passes or low likes, or into none.

    Uses the snapshot (score and hidden flag at swipe time), not today's ranking.
    Rescues are checked first, so a rescue is never also a low like. Both
    thresholds are inclusive (>= high, <= low). Order within a section follows
    `decisions`.
    """
    rescues: list[Mismatch] = []
    high_passes: list[Mismatch] = []
    low_likes: list[Mismatch] = []

    for d in decisions:
        m = Mismatch(d, current_rankings[d.posting_id])
        if d.swipe == "like" and d.hidden:
            rescues.append(m)
        elif d.swipe == "pass" and not d.hidden and d.score >= high:
            high_passes.append(m)
        elif d.swipe == "like" and not d.hidden and d.score <= low:
            low_likes.append(m)

    return Report(rescues=rescues, high_passes=high_passes, low_likes=low_likes)


def format_report(report: Report, *, fingerprint: str) -> list[str]:
    """The report's lines; fingerprint is today's, to mark edits since the swipe."""
    lines: list[str] = []
    for heading, section in (
        ("Rescues: hidden by a rule, you saved them", report.rescues),
        ("High score, passed", report.high_passes),
        ("Low score, liked", report.low_likes),
    ):
        lines.append(f"{heading} ({len(section)})")
        if not section:
            lines.append("  none")
        for m in section:
            d, now = m.decision, m.current
            changed = " *" if d.fingerprint != fingerprint else ""
            now_text = f"{now.score:+d}" + (" hidden" if now.hidden else "")
            lines.append(
                f"  {d.score:+5d} → {now_text}{changed}  [{d.facts_source}]"
                f"  #{d.posting_id}  {d.title}"
            )
            why = " · ".join(str(r) for r in d.reasons) or "no matching preferences"
            lines.append(f"          {why}")
    lines.append("score then → now · * preferences changed since the swipe")
    return lines
