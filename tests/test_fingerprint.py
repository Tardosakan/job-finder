import os
import re
import subprocess
import sys
from dataclasses import replace

from job_finder.rank.fingerprint import prefs_fingerprint
from job_finder.rank.prefs import (
    AdAge,
    FieldCheck,
    Keywords,
    Preference,
    RoleFamilies,
)

SENIOR = Preference(
    "senior", "experience", Keywords(("senior",), ("title",)), "hide", 0
)
LINUX = Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2)
REMOTE = Preference("remote", "location", FieldCheck("work_mode", "==", "remote"), "boost", 3)  # fmt: skip


def test_fingerprint_is_12_hex_digits():
    for prefs in ([SENIOR, LINUX], []):
        assert re.fullmatch(r"[0-9a-f]{12}", prefs_fingerprint(prefs))


def test_fingerprint_order_independent():
    assert prefs_fingerprint([SENIOR, LINUX, REMOTE]) == prefs_fingerprint(
        [REMOTE, SENIOR, LINUX]
    )


def test_fingerprint_changes_with_weight():
    heavier = replace(LINUX, weight=3)
    assert prefs_fingerprint([SENIOR, LINUX]) != prefs_fingerprint([SENIOR, heavier])


def test_fingerprint_changes_with_rule():
    before = prefs_fingerprint([SENIOR, LINUX])
    changes = [
        replace(LINUX, match=Keywords(("linux", "unix"), ("title",))),
        replace(LINUX, match=Keywords(("linux",), ("title", "description"))),
        replace(LINUX, action="push_down"),
        replace(LINUX, negate=True),
        replace(LINUX, label="linux skills"),
    ]
    for changed in changes:
        assert prefs_fingerprint([SENIOR, changed]) != before, changed


def test_fingerprint_ignores_disabled():
    off = replace(REMOTE, enabled=False)
    assert prefs_fingerprint([SENIOR, LINUX, off]) == prefs_fingerprint([SENIOR, LINUX])
    # ...so disabling a preference changes the fingerprint.
    assert prefs_fingerprint([SENIOR, LINUX, off]) != prefs_fingerprint(
        [SENIOR, LINUX, REMOTE]
    )


def test_fingerprint_ignores_db_id_and_group():
    # `prefs import` stores the same rules under new ids: the ranking is the same.
    stored = [replace(SENIOR, id=17), replace(LINUX, id=18, group="other")]
    assert prefs_fingerprint(stored) == prefs_fingerprint([SENIOR, LINUX])


def test_fingerprint_stable_across_processes():
    # Snapshots from last month must compare equal with today's: no per-run hashing.
    code = (
        "from job_finder.rank.prefs import Keywords, Preference\n"
        "from job_finder.rank.fingerprint import prefs_fingerprint\n"
        "print(prefs_fingerprint([Preference('linux', 'skill',"
        " Keywords(('linux',), ('title',)), 'boost', 2)]))"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout.strip()
        for seed in ("1", "2")
    }
    assert outputs == {prefs_fingerprint([LINUX])}


def test_fingerprint_changes_with_the_family_list():
    families = Preference(
        "my job type", "job_type", RoleFamilies(("network",)), "boost", 3
    )
    edited = replace(families, match=RoleFamilies(("network", "data")))
    assert prefs_fingerprint([families]) != prefs_fingerprint([edited])


def test_fingerprint_changes_with_the_age_steps():
    old = Preference("old ad", "other", AdAge((30, 90, 365)), "push_down", 3)
    later = replace(old, match=AdAge((60, 180, 365)))
    assert prefs_fingerprint([old]) != prefs_fingerprint([later])
