"""`collect` and `enrich` with sources from the registry and sources.toml."""

from pathlib import Path

import httpx
import pytest

from job_finder import cli
from job_finder.config import Settings
from job_finder.db.connection import connect
from job_finder.http import PoliteFetcher, make_client
from job_finder.sources.profession import ProfessionSource

PROFESSION_FIXTURES = Path(__file__).parent / "fixtures" / "profession"
ON = "[sources.profession]\nenabled = true\n"


def site(requested: list[str]) -> httpx.MockTransport:
    """profession.hu from fixtures: a full first page, a short second one."""
    pages = {
        1: (PROFESSION_FIXTURES / "search_page.html").read_text("utf-8"),
        2: (PROFESSION_FIXTURES / "page_short.html").read_text("utf-8"),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        path = request.url.raw_path.decode()
        if "/allasok/" not in path:
            return httpx.Response(404, text="")
        page = int(path.split("/allasok/")[1].split(",")[0])
        return httpx.Response(200, text=pages[page])

    return httpx.MockTransport(handler)


@pytest.fixture
def requested(monkeypatch) -> list[str]:
    """Every request the CLI's own HTTP client makes goes to the fixture site."""
    urls: list[str] = []
    monkeypatch.setattr(cli, "make_client", lambda: make_client(transport=site(urls)))
    return urls


def settings(tmp_path: Path, toml: str | None) -> Settings:
    path = tmp_path / "sources.toml"
    if toml is not None:
        path.write_text(toml, encoding="utf-8")
    return Settings(
        db_path=tmp_path / "jobs.db",
        log_dir=tmp_path / "logs",
        request_interval=0.0,  # only load_settings enforces the 5 s floor
        retry_wait=0.0,
        discord_webhook_url=None,
        sources_path=path,
    )


def with_searches(s: Settings, capsys, *keywords: str) -> Settings:
    for keyword in keywords:
        cli.main(["search", "add", keyword], settings=s)
    capsys.readouterr()
    return s


def test_collect_without_sources_toml_fails_naming_the_file(
    tmp_path, capsys, requested
):
    s = with_searches(settings(tmp_path, None), capsys, "helpdesk")
    assert cli.main(["collect", "--no-enrich"], settings=s) == 1
    assert "sources.toml" in capsys.readouterr().out
    assert requested == []


def test_bad_sources_toml_exits_2(tmp_path, capsys, requested):
    s = with_searches(settings(tmp_path, "[sources.profesion]\n"), capsys, "helpdesk")
    assert cli.main(["collect"], settings=s) == 2
    assert "profesion" in capsys.readouterr().err
    assert requested == []


def test_forbidden_adapter_notice_printed(tmp_path, capsys, requested):
    s = with_searches(settings(tmp_path, ON), capsys, "helpdesk")
    cli.main(["collect", "--no-enrich"], settings=s)
    out = capsys.readouterr().out
    assert (
        "profession.hu is on in sources.toml; its terms status: forbidden by ÁSZF VI.1"
        in out
    )
    assert requested  # it did run


def test_enrich_fetches_no_ad_pages_when_profession_off(tmp_path, capsys, requested):
    s = with_searches(settings(tmp_path, ON), capsys, "helpdesk")
    cli.main(["collect", "--no-enrich"], settings=s)
    before = len(requested)
    (tmp_path / "sources.toml").write_text(
        "[sources.profession]\nenabled = false\n", encoding="utf-8"
    )
    capsys.readouterr()
    cli.main(["enrich"], settings=s)
    assert "Ads read: 0" in capsys.readouterr().out
    assert len(requested) == before


def _stored(db: Path) -> tuple[list[tuple], list[tuple]]:
    conn = connect(db)
    try:
        columns = [
            r["name"]
            for r in conn.execute("PRAGMA table_info(postings)")
            if r["name"] not in ("id", "first_run_id")
        ]
        postings = conn.execute(
            f"SELECT {', '.join(columns)} FROM postings ORDER BY source, source_id"
        ).fetchall()
        searches = conn.execute(
            "SELECT source, keyword, pages_fetched, cards_parsed, parse_errors,"
            " no_results, error FROM run_searches ORDER BY source, keyword"
        ).fetchall()
        return [tuple(r) for r in postings], [tuple(r) for r in searches]
    finally:
        conn.close()


def test_registry_path_stores_same_postings_as_direct_source(
    tmp_path, capsys, requested
):
    keywords = ("helpdesk", "it support", "rendszergazda")

    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    old_dir.mkdir()
    new_dir.mkdir()

    # Before this step: cli wired ProfessionSource directly.
    old = with_searches(settings(old_dir, None), capsys, *keywords)
    old_urls: list[str] = []
    direct = ProfessionSource(
        PoliteFetcher(
            make_client(transport=site(old_urls)), min_interval=0.0, retry_wait=0.0
        )
    )
    cli.main(["collect", "--no-enrich"], settings=old, sources={"profession": direct})

    new = with_searches(settings(new_dir, ON), capsys, *keywords)
    cli.main(["collect", "--no-enrich"], settings=new)

    assert requested == old_urls
    postings, searches = _stored(new.db_path)
    assert postings and searches
    assert (postings, searches) == _stored(old.db_path)
