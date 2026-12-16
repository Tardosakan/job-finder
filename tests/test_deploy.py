import configparser
from pathlib import Path

from job_finder.config import load_settings
from job_finder.pacing import SEARCHES_END
from job_finder.web.app import JOBS_READY_AT

UNITS = Path(__file__).parent.parent / "deploy" / "systemd"


def unit(name: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str  # type: ignore[assignment]  # keys are case-sensitive
    parser.read(UNITS / name)
    return parser


def test_web_unit_listens_on_loopback_with_the_venv_script():
    service = unit("job-finder-web.service")["Service"]
    exec_start = service["ExecStart"].split()
    assert exec_start[:2] == ["/srv/job-finder/.venv/bin/job-finder", "web"]
    assert exec_start[exec_start.index("--host") + 1] == "127.0.0.1"
    port = int(exec_start[exec_start.index("--port") + 1])
    assert port == load_settings({}).web_port


def test_web_unit_is_hardened():
    parsed = unit("job-finder-web.service")
    service = parsed["Service"]
    assert service["User"] == "tardos"
    assert service["NoNewPrivileges"] == "yes"
    assert service["ProtectHome"] == "yes"
    assert service["ProtectSystem"] == "strict"
    assert service["PrivateTmp"] == "yes"
    # Write access only to the folder holding the DB and its -wal/-shm.
    assert service["ReadWritePaths"] == "/srv/job-finder/data"
    assert service["IPAddressDeny"] == "any"
    assert service["IPAddressAllow"] == "localhost"
    assert service["Restart"] == "on-failure"
    assert parsed["Unit"]["OnFailure"] == "job-finder-alert@%n.service"
    assert parsed["Install"]["WantedBy"] == "multi-user.target"


def test_collect_at_matches_the_timer():
    # The empty Feed says "Next run tomorrow at 07:00": when the new jobs are in. The
    # night run starts at 01:00 and spreads its searches until 05:30 (pacing.py),
    # leaving the ad pages and the AI their time before it.
    on_calendar = unit("job-finder.timer")["Timer"]["OnCalendar"]
    assert on_calendar == "*-*-* 01:00:00"
    assert JOBS_READY_AT == "07:00"
    assert SEARCHES_END.strftime("%H:%M") < JOBS_READY_AT


def test_backup_runs_before_the_night_run():
    # Each backup is the state from before that night's collect (01:00): a clean
    # restore point, never a run half done.
    on_calendar = unit("job-finder-backup.timer")["Timer"]["OnCalendar"]
    assert on_calendar == "*-*-* 00:30:00"


def test_worker_unit_is_hardened():
    parsed = unit("job-finder-worker.service")
    service = parsed["Service"]
    assert service["ExecStart"] == "/srv/job-finder/.venv/bin/job-finder worker"
    assert service["User"] == "tardos"
    assert service["ProtectSystem"] == "strict"
    assert service["ProtectHome"] == "yes"
    assert service["ReadWritePaths"] == (
        "/srv/job-finder/data -/srv/job-finder/claude-code"
    )
    assert service["IPAddressDeny"] == "any"
    assert service["IPAddressAllow"].split()[0] == "localhost"
    assert service["Restart"] == "on-failure"
    assert parsed["Unit"]["OnFailure"] == "job-finder-alert@%n.service"


def test_restore_drill_runs_monthly_and_only_reads_the_backups():
    service = unit("job-finder-restore-drill.service")
    assert service["Unit"]["OnFailure"] == "job-finder-alert@%n.service"
    assert (
        "restore-drill --dir /srv/job-finder-backups" in service["Service"]["ExecStart"]
    )
    writable = service["Service"]["ReadWritePaths"].split()
    assert "/srv/job-finder-backups" not in writable  # a drill never changes a backup
    assert service["Service"]["PrivateTmp"] == "yes"  # the restored copy lives there
    timer = unit("job-finder-restore-drill.timer")["Timer"]
    assert timer["OnCalendar"] == "*-*-01 00:45:00"  # after the 00:30 backup


def test_every_timer_is_enabled_in_the_deploy_runbook():
    # A timer that is never enabled silently never runs (the restore drill once).
    runbook = (Path(__file__).parents[1] / "docs" / "plan-deploy-asus.md").read_text()
    enabled = " ".join(
        line for line in runbook.splitlines() if "systemctl enable --now" in line
    )
    timers = sorted(p.name for p in (UNITS).glob("*.timer"))
    assert timers and all(t in enabled for t in timers), timers
