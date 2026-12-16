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


def test_extract_defaults():
    s = load_settings({})
    assert (s.extract_model, s.max_details, s.detail_days, s.anthropic_api_key) == (
        "claude-haiku-5-5",
        500,
        14,
        None,
    )


def test_extract_values_from_env():
    s = load_settings(
        {
            "JOB_FINDER_EXTRACT_MODEL": "claude-sonnet-5-5",
            "JOB_FINDER_MAX_DETAILS": "40",
            "JOB_FINDER_DETAIL_DAYS": "7",
            "ANTHROPIC_API_KEY": "sk-ant-test",
        }
    )
    assert (s.extract_model, s.max_details, s.detail_days, s.anthropic_api_key) == (
        "claude-sonnet-5-5",
        40,
        7,
        "sk-ant-test",
    )


def test_api_key_not_in_repr():
    s = load_settings({"ANTHROPIC_API_KEY": "sk-ant-secret"})
    assert "sk-ant-secret" not in repr(s)


def test_backup_defaults():
    s = load_settings({})
    assert (s.backup_dir, s.backup_keep) == (Path.home() / "job-finder-backups", 14)


def test_backup_values_from_env():
    s = load_settings(
        {"JOB_FINDER_BACKUP_DIR": "/mnt/b", "JOB_FINDER_BACKUP_KEEP": "30"}
    )
    assert (s.backup_dir, s.backup_keep) == (Path("/mnt/b"), 30)


def test_web_settings():
    assert load_settings({}).web_port == 8765
    assert load_settings({"JOB_FINDER_WEB_PORT": "9000"}).web_port == 9000


def test_cvs_are_tailored_by_opus():
    # 2026-11-11: Sonnet wrote broken Hungarian in the summary ("feladatokat vinni")
    # and claimed an industry the person had never worked in; Opus did not, 4 of 4.
    from job_finder.config import TAILOR_MODEL

    assert TAILOR_MODEL == "claude-opus-5-5"


def test_cost_webhook():
    env = {"DISCORD_COST_WEBHOOK_URL": "https://discord.example/cost"}
    assert load_settings(env).discord_cost_webhook_url == "https://discord.example/cost"
    assert load_settings({}).discord_cost_webhook_url is None


def test_ai_daily_limit():
    assert load_settings({}).ai_daily_limit_usd == 0.5
    env = {"JOB_FINDER_AI_DAILY_LIMIT_USD": "1.5"}
    assert load_settings(env).ai_daily_limit_usd == 1.5


@pytest.mark.parametrize(
    "name", ["JOB_FINDER_AI_DAILY_LIMIT_USD", "JOB_FINDER_AI_MONTHLY_CAP_USD"]
)
@pytest.mark.parametrize("value", ["-1", "inf", "nan"])
def test_env_limit_must_be_finite_and_not_negative(name, value):
    with pytest.raises(ValueError, match=name):
        load_settings({name: value})


def test_env_limit_zero_is_allowed():
    s = load_settings({"JOB_FINDER_AI_DAILY_LIMIT_USD": "0"})
    assert s.ai_daily_limit_usd == 0.0


def test_env_limit_that_is_not_a_number_names_the_variable():
    with pytest.raises(ValueError, match="JOB_FINDER_AI_DAILY_LIMIT_USD"):
        load_settings({"JOB_FINDER_AI_DAILY_LIMIT_USD": "abc"})


def test_who_translates():
    assert load_settings({}).translate == "api"
    env = {"JOB_FINDER_TRANSLATE": " Subscription "}
    assert load_settings(env).translate == "subscription"
    with pytest.raises(ValueError, match="JOB_FINDER_TRANSLATE"):
        load_settings({"JOB_FINDER_TRANSLATE": "deepl"})


def test_free_cv_settings():
    assert load_settings({}).free_cv_logins == ()
    s = load_settings(
        {
            "JOB_FINDER_FREE_CV_LOGINS": " Me@Example.com , ,other@x.org",
            "JOB_FINDER_CLAUDE_BIN": "/usr/local/bin/claude",
            "JOB_FINDER_CLAUDE_CONFIG_DIR": "/srv/job-finder/claude-code",
        }
    )
    assert s.free_cv_logins == ("me@example.com", "other@x.org")
    assert s.claude_bin == "/usr/local/bin/claude"
    assert s.claude_config_dir == Path("/srv/job-finder/claude-code")
