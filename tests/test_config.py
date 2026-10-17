from pathlib import Path

import pytest

from job_finder.config import load_settings


def test_defaults():
    s = load_settings({})
    assert (
        s.db_path,
        s.log_dir,
        s.request_interval,
        s.retry_wait,
        s.discord_webhook_url,
    ) == (Path("job-finder.db"), Path("logs"), 5.0, 30.0, None)


def test_interval_below_five_seconds_rejected():
    with pytest.raises(ValueError):
        load_settings({"JOB_FINDER_REQUEST_INTERVAL": "1"})


def test_empty_webhook_is_none():
    assert load_settings({"DISCORD_WEBHOOK_URL": ""}).discord_webhook_url is None


def test_values_from_env():
    s = load_settings(
        {
            "JOB_FINDER_DB": "/data/jobs.db",
            "JOB_FINDER_REQUEST_INTERVAL": "7.5",
            "DISCORD_WEBHOOK_URL": "https://discord.example/hook",
        }
    )
    assert (s.db_path, s.request_interval, s.discord_webhook_url) == (
        Path("/data/jobs.db"),
        7.5,
        "https://discord.example/hook",
    )
