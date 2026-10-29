"""The committed alert emails must hold no personal data (real ones stay in local/alerts/)."""

import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "alerts"
EMAILS = sorted(FIXTURES.glob("*.eml"))

_ADDRESS = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
_ALLOWED_DOMAINS = {"example.com", "profession.hu", "bounce.profession.hu"}


def test_there_are_fixtures() -> None:
    assert {p.name for p in EMAILS} >= {"search_alert.eml", "top5.eml", "applied.eml"}


@pytest.mark.parametrize("path", EMAILS, ids=lambda p: p.name)
def test_fixtures_hold_no_personal_data(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    domains = {m.group(1).lower() for m in _ADDRESS.finditer(text)}
    assert domains <= _ALLOWED_DOMAINS
    assert re.search(r"^To: (?:.*<)?[\w.]+@example\.com>?$", text, re.MULTILINE)
    # Tracking tokens and account ids.
    assert not re.search(r"click_from_newsletter/(?!TOKEN/)", text)
    assert not re.search(r"(?:s_login_id|nid|pm_event_id)=(?!0\b)", text)
    assert not re.search(
        r"/(?:leiratkozas|newsletter-adv-list|regisztracio)/(?!TOKEN\b|0\b)", text
    )
    assert not re.search(r"[?&;]r=(?!TOKEN\b)", text)
    assert "rnd_val=" not in text  # the open-tracking pixel
    # Ad ids are invented (31000xx): a real one means a link was left unrewritten.
    ad_ids = re.findall(r"/allas/(?:[^/?\"]*-)?(\d+)", text)
    assert all(i.startswith("3100") for i in ad_ids), ad_ids
    # Headers that carry the real route, addresses and signatures.
    for header in (
        "Received:",
        "DKIM-Signature:",
        "ARC-",
        "Delivered-To:",
        "Return-Path:",
    ):
        assert not re.search(rf"^{header}", text, re.MULTILINE), header
    # The greeting uses the account holder's first name.
    greetings = re.findall(r"Kedves ([^!<]+)!", text)
    assert set(greetings) <= {"Teszt"}
    names = re.findall(r"^To: (.*?) ?<", text, re.MULTILINE)
    assert set(names) <= {"Teszt Elek"}


@pytest.mark.parametrize("name", ["search_alert.eml", "top5.eml"])
def test_alerts_have_invented_ads_and_greeting(name: str) -> None:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    assert re.findall(r"/allas/(?:[^/?\"]*-)?(\d+)", text)
    assert "Kedves Teszt!" in text
