# Collector (Phases 1–4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every morning, unattended on the Asus, collect job cards from profession.hu for the user's saved searches into SQLite, without duplicates, and raise an alert when collection looks broken.

**Architecture:** A plain-Python core library (`sources/`, `db/`, `pipeline.py`, `health.py`) with a thin argparse CLI on top. `ProfessionSource` fetches search pages through a `PoliteFetcher` (honest user-agent, minimum interval, one retry) and parses cards with BeautifulSoup into `JobCard` records. Ingest upserts them by `(source, source_id)`, every run is logged to `runs`/`run_searches`, and a health check turns the run's numbers into problems (+ optional Discord alert). A systemd user timer runs `job-finder collect` daily.

**Tech Stack:** Python 3.12, uv, httpx (client + `MockTransport` for tests), beautifulsoup4 (`html.parser`, no lxml), python-dotenv, stdlib `sqlite3` / `argparse` / `logging`, pytest, ruff, pyright, systemd user units.

**Spec:** `docs/design.md` (phases 1–4 of §9). Read §3, §4 (recon facts), §5, §6 and §11 before starting.

## Global Constraints

- Python `>=3.12`, `uv`-managed, src layout; run everything via `uv run` (see `CLAUDE.md`).
- User-agent, exactly: `job-finder/<package version> (+https://github.com/Tardosakan/job-finder)` — no browser user-agent, no proxies, no captcha solving, no block evasion.
- At least **5 seconds** between any two requests to a site (`JOB_FINDER_REQUEST_INTERVAL`, default `5`); default **2** pages per saved search, hard maximum **5**; collection runs **once per day**.
- Only saved searches are fetched — never a whole-site crawl.
- On HTTP 403 or 429 from a source: stop querying that source for the rest of the run. Never retry those.
- Secrets (`DISCORD_WEBHOOK_URL`) only in `.env`; `*.db` and `logs/` stay git-ignored (already in `.gitignore`).
- Tests never touch the network; HTML fixtures contain no real company names (anonymised).
- Store site text as shown (UTF-8 Hungarian, original case); normalise only in derived fields.
- Personal tables carry `profile_id` (single `default` profile in this plan).
- Each task ends with `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pyright` clean.
- Working style: Claude writes the code; the user runs the commands and pastes output. Explain each command and its flags when handing it over.

## Review Focus

1. **Keywords with spaces or accents** ("it support", "junior üzemeltető") must be URL-encoded into the path and return results → Task 3 test `test_search_url_encodes_spaces_and_accents`.
2. **A search with no results returns HTTP 404**; that is "no results", not an error, and must not raise a health failure → Task 3 `test_404_on_first_page_means_no_results`, Task 5 `test_all_searches_no_results_is_warning_not_failure`.
3. **Posting dates have no year**: "December 30." seen on 2 January belongs to the previous year; "Tegnap 02:19" is yesterday → Task 2 `test_posted_date_*`.
4. **The same job found by two keywords in one run** is stored once and counted as new once → Task 4 `test_upsert_dedups_within_one_call`, Task 6 `test_job_found_by_two_keywords_counts_once`.
5. **One malformed card** (no title link) is skipped and counted as a parse error, while the other cards on the page still parse → Task 2 `test_malformed_card_counted_not_fatal`.

---

## File Structure

```
src/job_finder/
  __init__.py            # main() -> delegates to cli.main (modify)
  cli.py                 # argparse commands: init, search add/list/remove, collect, runs, jobs
  config.py              # Settings + load_settings() from env/.env
  logging_setup.py       # file + stderr logging
  http.py                # USER_AGENT, make_client(), PoliteFetcher, FetchError
  sources/
    __init__.py
    base.py              # JobCard, ParsedPage, SearchOutcome, Source protocol, SourceBlocked
    profession.py        # parse_search_page(), parse_posted_date(), ProfessionSource
  db/
    __init__.py          # open_db() = connect + migrate
    connection.py        # connect()
    migrate.py           # migrate()
    migrations/0001_initial.sql
    searches.py          # profiles + saved searches
    postings.py          # upsert_cards(), recent_postings()
    runs.py              # start_run(), record_search(), finish_run(), recent_runs()
  pipeline.py            # run_collect() -> RunReport
  health.py              # Problem, evaluate(), overall_status()
  notify.py              # format_alert(), send_discord()
deploy/systemd/job-finder.service, job-finder.timer
tests/
  conftest.py            # in-memory/tmp DB fixture
  fixtures/profession/search_page.html, page_short.html
  test_profession_parser.py, test_http.py, test_profession_source.py,
  test_db.py, test_pipeline.py, test_health.py, test_notify.py, test_cli.py, test_config.py
```

---

### Task 1: Reachability and terms-of-use gate (manual, no code)

Phase 1 of the spec. Decides whether the rest of this plan runs.

**Files:** none (results recorded in this plan's checkboxes and the task report).

- [ ] **Step 1: Fix `docs/` ownership** so the plan and later docs can be edited: user runs `! sudo chown -R lauber:lauber docs`. Expected: `ls -ld docs` shows `lauber lauber`.
- [ ] **Step 2: Reachability from the Asus** (not from WSL — the Asus's home IP is what the site will see). User runs:
  `curl -s -o /tmp/pf.html -w "%{http_code}\n" -A "job-finder/0.1.0 (+https://github.com/Tardosakan/job-finder)" "https://www.profession.hu/allasok/1,0,0,helpdesk" && grep -c 'dsx-job-card-basic' /tmp/pf.html`
  Expected: `200` and a count of about `20`. If `403`/captcha → stop and report.
- [ ] **Step 3: User reads the profession.hu ÁSZF** (terms of use, linked in the site footer) for any clause on automated access, scraping, robots or data collection. Record the verdict and the clause text in the task report.
- [ ] **Step 4: Gate.**
  - Allowed / silent → continue with Task 2.
  - Forbidden → **stop this plan.** Per the design's decision, scraping stops at once; the email-alert source gets its own plan. Do not start Task 2.
- [ ] **Step 5: Confirm the GitHub repo URL** used in the user-agent (`https://github.com/Tardosakan/job-finder`). If different, update the Global Constraints line before Task 3.

---

### Task 2: Job card model and profession.hu page parser

**Files:**
- Modify: `pyproject.toml` (via `uv add beautifulsoup4`)
- Create: `src/job_finder/sources/__init__.py` (empty), `src/job_finder/sources/base.py`, `src/job_finder/sources/profession.py`
- Create: `tests/fixtures/profession/search_page.html`, `tests/fixtures/profession/page_short.html`
- Test: `tests/test_profession_parser.py`

**Interfaces:**
- Produces (`sources/base.py`):
  ```python
  @dataclass(frozen=True, slots=True)
  class JobCard:
      source: str                    # "profession"
      source_id: str                 # "3000001"
      url: str                       # canonical: ad URL with query string removed
      title: str
      company: str | None
      location: str | None
      categories: tuple[str, ...]    # from data-category1, data-category2 (non-empty only)
      requirements: tuple[str, ...]  # bullets of "-details-requirements", as shown
      experience: str | None         # first requirement containing "tapasztalat" or starting "Pályakezdő"
      salary: str | None             # "-details-salary" text, as shown
      employment: tuple[str, ...]    # bullets of "-details-classificationType"
      tags: tuple[str, ...]          # bullets of "-details-techStacks"
      posted_text: str | None        # "-details-start-date" text without the "feladva:" prefix
      posted_on: date | None

  @dataclass(frozen=True, slots=True)
  class ParsedPage:
      cards: list[JobCard]
      parse_errors: list[str]        # card ids (or "?") that could not be parsed
  ```
- Produces (`sources/profession.py`):
  `SOURCE_NAME = "profession"`, `CARDS_PER_PAGE = 20`,
  `parse_search_page(html: str, *, today: date) -> ParsedPage`,
  `parse_posted_date(text: str, *, today: date) -> date | None`.

**Markup facts (from recon, 2026-10-17):** each card is `div.dsx-job-card-basic` with `data-card-id="detailed-job-card-<id>"`. Title and URL: `h2 a` (its `href`; `data-category1`/`data-category2` on the same `<a>`). Company: `span[aria-label="Hirdető cég"]` — its own text only, **excluding** the nested rating `<span id="…-details-advertiser-rating">` ("3,9"). Location: `#detailed-job-card-<id>-details-location strong`. Other fields: element ids `detailed-job-card-<id>-details-{requirements|salary|classificationType|techStacks|start-date}`; bullet lists split on `•`, whitespace collapsed. A `div.dsx-job-card-compact` with `{{ data.class }}` is a JS template and must be ignored (not an error). Bullets: split on `•`, trim, drop empties.

- [ ] **Step 1: Add the dependency.** Run `uv add beautifulsoup4`. Expected: `pyproject.toml` dependencies list `beautifulsoup4`, `uv.lock` updated.

- [ ] **Step 2: Write the fixtures.** Build `search_page.html` from the real card markup above (structure kept, content anonymised) containing exactly:
  - Card `3000001`: title "IT Helpdesk munkatárs", href `https://www.profession.hu/allas/it-helpdesk-munkatars-pelda-informatika-kft-budapest-3000001?keyword=helpdesk&hash=abc123`, company "Példa Informatika Kft." with nested rating "3,9", location "Budapest XIII.kerület", data-category1 "IT üzemeltetés, Telekommunikáció", data-category2 "IT support, Helpdesk", requirements "1-3 év tapasztalat • Nem kell nyelvtudás", employment "Teljes munkaidő • Kötött munkarend •\nAlkalmazotti jogviszony", techStacks "MS OFFICE • WINDOWS", no salary element, start-date "feladva: Szeptember 30.".
  - Card `3000002`: title "Rendszergazda", company "Minta Rendszerház Zrt." (no rating), location "Budapest", requirements "Nem kell tapasztalat • Angol középfok • Német felsőfok", salary "Br. 600e - 700e Ft havi bér", no techStacks, start-date "feladva: Tegnap 02:19".
  - Card `3000003`: title "Pályakezdő IT support", company "Teszt Szerviz Bt.", requirements "Pályakezdő/friss diplomás • Angol középfok", start-date "feladva: December 30.".
  - Card `3000004`: a `dsx-job-card-basic` with valid `data-card-id` but **no `h2 a`** (malformed).
  - One `dsx-job-card-compact {{ data.class }}` template block.
  
  `page_short.html`: same page shell with only card `3000001` (used by Task 3 for "fewer than 20 cards → last page").

- [ ] **Step 3: Write the failing tests** in `tests/test_profession_parser.py`:

```python
TODAY = date(2026, 10, 17)

def test_parses_valid_cards_only():
    page = parse_search_page(FIXTURE.read_text("utf-8"), today=TODAY)
    assert [c.source_id for c in page.cards] == ["3000001", "3000002", "3000003"]

def test_card_fields_as_shown():
    a = cards_by_id()["3000001"]
    assert a.source == "profession"
    assert a.url == "https://www.profession.hu/allas/it-helpdesk-munkatars-pelda-informatika-kft-budapest-3000001"
    assert a.title == "IT Helpdesk munkatárs"
    assert a.company == "Példa Informatika Kft."          # rating "3,9" excluded
    assert a.location == "Budapest XIII.kerület"
    assert a.categories == ("IT üzemeltetés, Telekommunikáció", "IT support, Helpdesk")
    assert a.requirements == ("1-3 év tapasztalat", "Nem kell nyelvtudás")
    assert a.experience == "1-3 év tapasztalat"
    assert a.employment == ("Teljes munkaidő", "Kötött munkarend", "Alkalmazotti jogviszony")
    assert a.tags == ("MS OFFICE", "WINDOWS")
    assert a.salary is None
    assert a.posted_text == "Szeptember 30."
    assert a.posted_on == date(2026, 9, 30)

def test_optional_fields_missing_or_present():
    b = cards_by_id()["3000002"]
    assert b.salary == "Br. 600e - 700e Ft havi bér"
    assert b.tags == ()
    assert b.experience == "Nem kell tapasztalat"
    assert b.posted_on == date(2026, 10, 16)              # "Tegnap 02:19"
    assert cards_by_id()["3000003"].experience == "Pályakezdő/friss diplomás"

def test_malformed_card_counted_not_fatal():
    page = parse_search_page(FIXTURE.read_text("utf-8"), today=TODAY)
    assert page.parse_errors == ["3000004"]               # template card is not an error

def test_page_without_cards():
    assert parse_search_page("<html><body>nincs találat</body></html>", today=TODAY) == ParsedPage([], [])

@pytest.mark.parametrize(("text", "today", "expected"), [
    ("Szeptember 30.", date(2026, 10, 17), date(2026, 9, 30)),
    ("December 30.", date(2027, 1, 2), date(2026, 12, 30)),    # year rollover
    ("December 30.", date(2026, 10, 17), date(2025, 12, 30)),  # future month → last year
    ("Október 17.", date(2026, 10, 17), date(2026, 10, 17)),
    ("Tegnap 02:19", date(2026, 3, 1), date(2026, 2, 28)),
    ("Ma 08:15", date(2026, 10, 17), date(2026, 10, 17)),
    ("valami más", date(2026, 10, 17), None),
])
def test_posted_date(text, today, expected):
    assert parse_posted_date(text, today=today) == expected
```

- [ ] **Step 4: Run the tests to verify they fail.** Run: `uv run pytest tests/test_profession_parser.py -v`. Expected: collection error / `ImportError` for `job_finder.sources`.

- [ ] **Step 5: Implement `base.py` dataclasses and `parse_search_page` / `parse_posted_date`** in `sources/profession.py`. Month names are matched case-insensitively against `január … december` (with accents: `február, március, április, május, június, július, augusztus, szeptember, október, november, december`). A day/month later than `today` belongs to `today.year - 1`. "Ma" (format assumed, not yet seen live) = today. Any card that raises during field extraction is recorded in `parse_errors` by its id and skipped. *Optional user contribution: `parse_posted_date`'s year-inference rule is a good 5–10 line piece for the user to write.*

- [ ] **Step 6: Run the tests to verify they pass.** Run: `uv run pytest tests/test_profession_parser.py -v`. Expected: all PASS. Then `uv run ruff check . && uv run pyright`.

- [ ] **Step 7: Commit.**
```bash
git add pyproject.toml uv.lock src/job_finder/sources tests/fixtures tests/test_profession_parser.py
git commit -m "feat: parse profession.hu search result cards"
```

---

### Task 3: Polite HTTP fetching and the profession.hu source

**Files:**
- Modify: `pyproject.toml` (via `uv add httpx python-dotenv`)
- Create: `src/job_finder/config.py`, `src/job_finder/http.py`
- Modify: `src/job_finder/sources/base.py` (add outcome/protocol/exception), `src/job_finder/sources/profession.py` (add `ProfessionSource`)
- Test: `tests/test_config.py`, `tests/test_http.py`, `tests/test_profession_source.py`

**Interfaces:**
- Consumes: `parse_search_page`, `CARDS_PER_PAGE`, `JobCard` (Task 2).
- Produces (`config.py`):
  ```python
  @dataclass(frozen=True)
  class Settings:
      db_path: Path                 # JOB_FINDER_DB, default "job-finder.db"
      log_dir: Path                 # JOB_FINDER_LOG_DIR, default "logs"
      request_interval: float       # JOB_FINDER_REQUEST_INTERVAL, default 5.0; values < 5 raise ValueError
      retry_wait: float             # JOB_FINDER_RETRY_WAIT, default 30.0
      discord_webhook_url: str | None  # DISCORD_WEBHOOK_URL, empty → None
  def load_settings(env: Mapping[str, str] | None = None) -> Settings
      # env=None: load .env (python-dotenv, no override of real env vars), then read os.environ
  ```
- Produces (`http.py`):
  ```python
  USER_AGENT: str   # f"job-finder/{importlib.metadata.version('job-finder')} (+https://github.com/Tardosakan/job-finder)"
  class FetchError(Exception): ...
  def make_client(*, timeout: float = 20.0, transport: httpx.BaseTransport | None = None) -> httpx.Client
      # sets User-Agent and Accept-Language: hu, follows redirects
  class PoliteFetcher:
      def __init__(self, client: httpx.Client, *, min_interval: float, retry_wait: float,
                   sleep: Callable[[float], None] = time.sleep,
                   clock: Callable[[], float] = time.monotonic) -> None
      def get(self, url: str) -> httpx.Response
          # waits so that consecutive requests are >= min_interval apart (across all calls);
          # on 5xx or httpx.TransportError: sleep(retry_wait), retry once, then raise FetchError;
          # 2xx/3xx/4xx responses are returned as-is (caller interprets 403/404/429)
  ```
- Produces (`sources/base.py` additions):
  ```python
  class SourceBlocked(Exception):
      def __init__(self, source: str, status_code: int) -> None   # .source, .status_code
  @dataclass(frozen=True, slots=True)
  class SearchOutcome:
      source: str
      keyword: str
      pages_fetched: int
      cards: list[JobCard]
      parse_errors: int
      no_results: bool = False       # first page answered 404
      error: str | None = None       # fetch failure message for this keyword
  class Source(Protocol):
      name: str
      def search(self, keyword: str, max_pages: int) -> SearchOutcome: ...
  ```
- Produces (`sources/profession.py`):
  `search_url(keyword: str, page: int) -> str` → `https://www.profession.hu/allasok/{page},0,0,{quote(keyword, safe='')}`;
  `class ProfessionSource: name = "profession"; __init__(self, fetcher: PoliteFetcher, *, today: Callable[[], date] = date.today); search(...)`.
  Paging: pages 1..max_pages; stop early on 404 (page 1 → `no_results=True`), or when a page has fewer than `CARDS_PER_PAGE` cards. 403/429 → raise `SourceBlocked`. `FetchError` → return outcome with cards so far and `error=str(exc)`. Duplicate card ids across pages are kept once.

- [ ] **Step 1: Add dependencies.** Run `uv add httpx python-dotenv`. Expected: both in `pyproject.toml`.

- [ ] **Step 2: Write the failing tests.**

`tests/test_config.py`:
```python
def test_defaults():
    s = load_settings({})
    assert (s.db_path, s.log_dir, s.request_interval, s.retry_wait, s.discord_webhook_url) == (
        Path("job-finder.db"), Path("logs"), 5.0, 30.0, None)

def test_interval_below_five_seconds_rejected():
    with pytest.raises(ValueError):
        load_settings({"JOB_FINDER_REQUEST_INTERVAL": "1"})

def test_empty_webhook_is_none():
    assert load_settings({"DISCORD_WEBHOOK_URL": ""}).discord_webhook_url is None
```

`tests/test_http.py` (fake clock/sleep record waits; `httpx.MockTransport` handlers):
```python
def test_user_agent_is_honest():
    assert USER_AGENT.startswith("job-finder/") and "(+https://github.com/Tardosakan/job-finder)" in USER_AGENT
    assert "Mozilla" not in USER_AGENT
    # request seen by the transport carries exactly USER_AGENT

def test_waits_min_interval_between_requests():   # two gets at clock 0 → sleeps == [5.0] before the second
def test_retries_once_on_500_then_succeeds():      # handler 500 then 200 → response 200, sleeps include 30.0, 2 requests
def test_raises_fetch_error_after_second_failure(): # 503, 503 → FetchError; exactly 2 requests
def test_does_not_retry_403():                     # 403 → returned, 1 request
```

`tests/test_profession_source.py` (MockTransport routing by URL path; fetcher with no-op sleep):
```python
def test_search_url_encodes_spaces_and_accents():
    assert search_url("it support", 1) == "https://www.profession.hu/allasok/1,0,0,it%20support"
    assert search_url("junior üzemeltető", 2) == "https://www.profession.hu/allasok/2,0,0,junior%20%C3%BCzemeltet%C5%91"

def test_stops_after_short_page():         # page 1 = page_short.html → pages_fetched 1, 1 card, page 2 never requested
def test_fetches_up_to_max_pages():        # 20-card pages (fixture card repeated with distinct ids) → max_pages=2 → 2 requests
def test_404_on_first_page_means_no_results():
    out = source.search("xqzvw", 2)
    assert (out.no_results, out.pages_fetched, out.cards, out.error) == (True, 1, [], None)
def test_403_raises_source_blocked():      # → SourceBlocked with status_code 403
def test_429_raises_source_blocked():
def test_fetch_error_returns_partial_outcome():  # page 1 ok (20 cards), page 2 → FetchError → 20 cards, error set
def test_parse_errors_are_counted():       # search_page.html → parse_errors == 1
```

- [ ] **Step 3: Run tests to verify they fail.** Run: `uv run pytest tests/test_config.py tests/test_http.py tests/test_profession_source.py -v`. Expected: ImportError.

- [ ] **Step 4: Implement `config.py`, `http.py`, the `base.py` additions and `ProfessionSource`** with the interfaces above.

- [ ] **Step 5: Run tests to verify they pass.** Same command; expected all PASS; ruff + pyright clean.

- [ ] **Step 6: Commit.**
```bash
git add pyproject.toml uv.lock src/job_finder tests
git commit -m "feat: polite fetcher and profession.hu search source"
```

---

### Task 4: SQLite schema, migrations, saved searches and ingest

**Files:**
- Create: `src/job_finder/db/__init__.py`, `db/connection.py`, `db/migrate.py`, `db/migrations/0001_initial.sql`, `db/searches.py`, `db/postings.py`
- Test: `tests/conftest.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: `JobCard` (Task 2).
- Produces:
  ```python
  # db/connection.py
  def connect(path: Path | str) -> sqlite3.Connection
      # row_factory=sqlite3.Row; PRAGMA journal_mode=WAL (file DBs), foreign_keys=ON, busy_timeout=5000
  # db/migrate.py
  def migrate(conn: sqlite3.Connection) -> int
      # applies job_finder/db/migrations/NNNN_*.sql (importlib.resources) with NNNN > PRAGMA user_version,
      # each file in one transaction, then sets user_version = NNNN; returns the final version
  # db/__init__.py
  def open_db(path: Path | str) -> sqlite3.Connection   # connect + migrate
  # db/searches.py
  EXAMPLE_KEYWORDS: tuple[str, ...]   # the brief's 12, in order:
      # "helpdesk", "it support", "service desk", "rendszergazda", "junior üzemeltető",
      # "alkalmazásüzemeltető", "szerviztechnikus", "hálózatüzemeltető", "soc analyst",
      # "it biztonság junior", "technical support", "tesztelő"
  @dataclass(frozen=True) class SavedSearch: id: int; profile_id: int; source: str; keyword: str; max_pages: int; enabled: bool
  def ensure_default_profile(conn) -> int                       # profile named "default"
  def add_search(conn, profile_id: int, keyword: str, *, source: str = "profession", max_pages: int = 2) -> int
      # keyword: strip + collapse inner whitespace + casefold; empty → ValueError;
      # max_pages outside 1..5 → ValueError; duplicate (profile, source, keyword) → ValueError
  def list_searches(conn, profile_id: int | None = None) -> list[SavedSearch]
  def remove_search(conn, search_id: int) -> bool
  def planned_searches(conn) -> list[tuple[str, str, int]]
      # enabled searches of all profiles, unique (source, keyword), max_pages = the largest requested, sorted
  # db/postings.py
  @dataclass(frozen=True) class UpsertResult: new: int; seen: int
  def upsert_cards(conn, cards: Iterable[JobCard], *, seen_on: date) -> UpsertResult
      # new (source, source_id): insert with first_seen = last_seen = seen_on
      # existing: refresh card fields + last_seen; first_seen unchanged
      # a card repeated within the same call counts once; does not commit
  def recent_postings(conn, *, limit: int = 20) -> list[sqlite3.Row]   # newest first_seen first, then id desc
  ```

**Schema (`0001_initial.sql`)** — only the tables phases 1–4 use; later phases add theirs as new migrations:
```sql
CREATE TABLE profiles (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
CREATE TABLE saved_searches (
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  source TEXT NOT NULL, keyword TEXT NOT NULL,
  max_pages INTEGER NOT NULL DEFAULT 2 CHECK (max_pages BETWEEN 1 AND 5),
  enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
  UNIQUE (profile_id, source, keyword));
CREATE TABLE postings (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, source_id TEXT NOT NULL, url TEXT NOT NULL,
  title TEXT NOT NULL, company TEXT, location TEXT,
  categories TEXT NOT NULL DEFAULT '[]', requirements TEXT NOT NULL DEFAULT '[]', experience TEXT,
  salary TEXT, employment TEXT NOT NULL DEFAULT '[]', tags TEXT NOT NULL DEFAULT '[]',
  posted_text TEXT, posted_on TEXT,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  duplicate_of INTEGER REFERENCES postings(id),
  UNIQUE (source, source_id));
CREATE TABLE runs (
  id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL CHECK (status IN ('running', 'ok', 'warning', 'failed')),
  new_postings INTEGER NOT NULL DEFAULT 0, seen_postings INTEGER NOT NULL DEFAULT 0,
  problems TEXT NOT NULL DEFAULT '[]');
CREATE TABLE run_searches (
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  source TEXT NOT NULL, keyword TEXT NOT NULL,
  pages_fetched INTEGER NOT NULL, cards_parsed INTEGER NOT NULL, parse_errors INTEGER NOT NULL,
  no_results INTEGER NOT NULL DEFAULT 0, error TEXT,
  PRIMARY KEY (run_id, source, keyword));
```
JSON columns hold JSON arrays (`json.dumps(list, ensure_ascii=False)`); dates are ISO `YYYY-MM-DD`; timestamps ISO 8601 with UTC offset. Deferred to later migrations (per spec §6, not needed yet): `closed_at`, region/category on saved searches, `posting_details`, `extractions`, `categories`, `locations`, preferences, decisions, CV and application tables.

- [ ] **Step 1: Write the failing tests** (`conftest.py` provides `db` = `open_db(tmp_path / "t.db")`):
```python
def test_migrate_is_idempotent(tmp_path):
    conn = open_db(tmp_path / "t.db"); assert migrate(conn) == 1          # second call applies nothing
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

def test_add_search_normalises_keyword(db):
    pid = ensure_default_profile(db)
    add_search(db, pid, "  Junior   Üzemeltető ")
    assert [s.keyword for s in list_searches(db, pid)] == ["junior üzemeltető"]

def test_add_search_rejects_duplicates_and_bad_pages(db):  # same keyword twice → ValueError; max_pages=6 → ValueError; "  " → ValueError

def test_planned_searches_unions_profiles(db):
    # profile A "helpdesk" pages 1, profile B "helpdesk" pages 3, A "it support" disabled → [("profession", "helpdesk", 3)]

def test_second_upsert_adds_nothing(db):
    cards = parse_fixture()                            # 3 cards from Task 2 fixture
    assert upsert_cards(db, cards, seen_on=date(2026, 10, 17)) == UpsertResult(new=3, seen=0)
    assert upsert_cards(db, cards, seen_on=date(2026, 10, 18)) == UpsertResult(new=0, seen=3)
    row = db.execute("SELECT first_seen, last_seen FROM postings WHERE source_id='3000001'").fetchone()
    assert tuple(row) == ("2026-10-17", "2026-10-18")
    assert db.execute("SELECT count(*) FROM postings").fetchone()[0] == 3

def test_upsert_dedups_within_one_call(db):
    c = parse_fixture()[0]
    assert upsert_cards(db, [c, c], seen_on=date(2026, 10, 17)) == UpsertResult(new=1, seen=0)

def test_hungarian_text_round_trips(db):   # categories JSON contains "IT üzemeltetés, Telekommunikáció" unescaped
```

- [ ] **Step 2: Run tests to verify they fail.** `uv run pytest tests/test_db.py -v` → ImportError.
- [ ] **Step 3: Implement** the `db` package per the interfaces and schema. Ensure `migrations/*.sql` ships in the package (uv_build includes package data under `src/job_finder/`; verify with Step 4).
- [ ] **Step 4: Run tests to verify they pass.** Same command → PASS; ruff + pyright clean.
- [ ] **Step 5: Commit.**
```bash
git add src/job_finder/db tests/conftest.py tests/test_db.py
git commit -m "feat: sqlite schema, migrations, saved searches and dedup ingest"
```

---

### Task 5: Run health check

**Files:**
- Create: `src/job_finder/health.py`
- Test: `tests/test_health.py`

**Interfaces:**
- Consumes: `SearchOutcome` (Task 3).
- Produces:
  ```python
  # health.py
  @dataclass(frozen=True)
  class Problem:
      level: Literal["warning", "failed"]
      message: str
  PARSE_ERROR_LIMIT = 0.2
  def evaluate(outcomes: Sequence[SearchOutcome], blocked: Mapping[str, int], *, planned: int) -> list[Problem]
  def overall_status(problems: Sequence[Problem]) -> Literal["ok", "warning", "failed"]
  ```

**Rules (exact messages — they appear in Discord and `job-finder runs`):**

| Condition | Level | Message |
|---|---|---|
| `planned == 0` | failed | `No saved searches. Add one with: job-finder search add "<keyword>"` |
| each blocked source | failed | `{source} refused requests (HTTP {code}); stopped querying it for this run.` |
| every outcome that was actually fetched (not no_results, no error) parsed 0 cards, and at least one such outcome exists | failed | `0 jobs parsed from {n} searches - the site layout may have changed.` |
| all outcomes are `no_results` | warning | `All {n} searches returned no results.` |
| total parse errors / (cards + parse errors) > `PARSE_ERROR_LIMIT` | failed | `{pct}% of job cards failed to parse - the parser needs updating.` (pct rounded to integer) |
| an outcome with `error` (not the "skipped" ones) | warning | `'{keyword}': {error}` |
| a fetched, non-no_results outcome with 0 cards while others had cards | warning | `'{keyword}': page loaded but no job cards found.` |

`overall_status`: any failed → `"failed"`, else any warning → `"warning"`, else `"ok"`.

*Optional user contribution: the thresholds table is a judgement call — the user may tune `PARSE_ERROR_LIMIT` or the warning rules.*

- [ ] **Step 1: Write the failing tests** — one test per table row, named after the condition, asserting the exact `Problem`; plus:
```python
def test_healthy_run_has_no_problems():           # two outcomes with cards → [] and overall_status == "ok"
def test_all_searches_no_results_is_warning_not_failure():
    outs = [outcome("a", no_results=True), outcome("b", no_results=True)]
    assert evaluate(outs, {}, planned=2) == [Problem("warning", "All 2 searches returned no results.")]
def test_overall_status_precedence():              # [warning, failed] → "failed"
```
- [ ] **Step 2: Run to verify fail.** `uv run pytest tests/test_health.py -v`.
- [ ] **Step 3: Implement** `health.py`.
- [ ] **Step 4: Run to verify pass**; ruff + pyright clean.
- [ ] **Step 5: Commit.**
```bash
git add src/job_finder/health.py tests/test_health.py
git commit -m "feat: run health check rules"
```

---

### Task 6: Collection pipeline, run log and Discord alert

**Files:**
- Create: `src/job_finder/db/runs.py`, `src/job_finder/pipeline.py`, `src/job_finder/notify.py`
- Test: `tests/test_pipeline.py`, `tests/test_notify.py`

**Interfaces:**
- Consumes: `Source`, `SearchOutcome`, `SourceBlocked` (Task 3); `planned_searches`, `upsert_cards` (Task 4); `evaluate`, `overall_status`, `Problem` (Task 5).
- Produces:
  ```python
  # db/runs.py
  def start_run(conn, *, started_at: datetime) -> int                       # status 'running', commits
  def record_search(conn, run_id: int, outcome: SearchOutcome) -> None
  def finish_run(conn, run_id: int, *, finished_at: datetime, status: str, new: int, seen: int,
                 problems: Sequence[Problem]) -> None                       # problems stored as JSON [{"level","message"}]
  def recent_runs(conn, *, limit: int = 10) -> list[sqlite3.Row]
  # pipeline.py
  @dataclass
  class RunReport:
      run_id: int
      status: str                    # "ok" | "warning" | "failed"
      outcomes: list[SearchOutcome]
      new_postings: int
      seen_postings: int
      blocked: dict[str, int]        # source name → HTTP status that blocked it
      problems: list[Problem]
  def run_collect(conn, sources: Mapping[str, Source], *, now: Callable[[], datetime]) -> RunReport
  # notify.py
  DISCORD_LIMIT = 2000
  def format_alert(report: RunReport) -> str
  def send_discord(webhook_url: str, text: str, *, client: httpx.Client) -> bool   # never raises; logs and returns False on failure
  ```

`format_alert`: first line `job-finder run #{run_id}: {status.upper()}`, then one `- {message}` line per problem, then `New jobs: {new}, already seen: {seen}`; truncated to `DISCORD_LIMIT` characters ending with `…` if longer.

Flow: `start_run` → for each `planned_searches` entry: skip (outcome with `error="skipped: source blocked earlier in this run"`, 0 pages) if its source is blocked; unknown source name → outcome with `error="unknown source"`; else `search()`; on `SourceBlocked` record `blocked[source] = code` and an outcome with `error=f"blocked (HTTP {code})"`; `upsert_cards(..., seen_on=now().date())`; `record_search`; **commit after each search** so a crash keeps earlier results. Then `problems = evaluate(outcomes, blocked, planned=len(plan))`, `status = overall_status(problems)`, `finish_run`. An unexpected exception marks the run `failed` with the exception text as a problem and re-raises.

- [ ] **Step 1: Write the failing tests** (fake `Source` returning canned outcomes; `now` fixed at `2026-10-17T07:00+02:00`):
```python
def test_run_stores_cards_and_logs_searches(db):
    # searches "helpdesk", "rendszergazda"; fake returns 2 and 1 distinct cards
    report = run_collect(db, {"profession": fake}, now=NOW)
    assert (report.new_postings, report.seen_postings) == (3, 0)
    assert db.execute("SELECT count(*) FROM run_searches WHERE run_id=?", (report.run_id,)).fetchone()[0] == 2
    assert db.execute("SELECT status FROM runs WHERE id=?", (report.run_id,)).fetchone()[0] == report.status

def test_job_found_by_two_keywords_counts_once(db):
    # both keywords return the same card 3000001 → new_postings == 1, seen_postings == 0, postings count == 1

def test_blocked_source_is_not_queried_again(db):
    # 3 searches; fake raises SourceBlocked("profession", 403) on the first → fake.calls == 1,
    # report.blocked == {"profession": 403}, the other two outcomes have error "skipped: source blocked earlier in this run"

def test_second_run_same_day_adds_nothing(db):   # run twice with same fake → second report.new_postings == 0

def test_crash_marks_run_failed(db):             # fake raises RuntimeError("boom") → pytest.raises; runs.status == "failed"
def test_format_alert_truncates_to_discord_limit(): # 200 problems → len == 2000 and endswith "…"
def test_send_discord_posts_content():             # MockTransport receives JSON {"content": text}; returns True
def test_send_discord_failure_does_not_raise():    # transport raises httpx.ConnectError → returns False
```
- [ ] **Step 2: Run to verify fail.** `uv run pytest tests/test_pipeline.py tests/test_notify.py -v` → ImportError.
- [ ] **Step 3: Implement** `db/runs.py`, `pipeline.py` and `notify.py` per interfaces.
- [ ] **Step 4: Run to verify pass**; ruff + pyright clean.
- [ ] **Step 5: Commit.**
```bash
git add src/job_finder/db/runs.py src/job_finder/pipeline.py src/job_finder/notify.py tests/test_pipeline.py tests/test_notify.py
git commit -m "feat: collection pipeline with per-run log and discord alert"
```

---

### Task 7: Command-line interface, logging and first live run

**Files:**
- Create: `src/job_finder/cli.py`, `src/job_finder/logging_setup.py`
- Modify: `src/job_finder/__init__.py` (`main()` → `raise SystemExit(cli.main())`)
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  ```python
  # logging_setup.py
  def configure_logging(log_dir: Path, *, verbose: bool = False) -> None
      # RotatingFileHandler log_dir/"job-finder.log" (1 MB × 5) + stderr; creates log_dir
  # cli.py
  def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None,
           sources: Mapping[str, Source] | None = None) -> int
  ```
  Commands (all open the DB with `open_db(settings.db_path)`, so migrations always apply):
  - `init [--example]` — ensure default profile; with `--example` add `EXAMPLE_KEYWORDS` (skip ones already present). Prints `Database ready: <path>` and `Added N example searches.`
  - `search add KEYWORD [--pages N]` · `search list` (columns: id, keyword, pages, enabled) · `search remove ID`
  - `collect` — builds `ProfessionSource(PoliteFetcher(make_client(), min_interval=settings.request_interval, retry_wait=settings.retry_wait))` unless `sources` is injected; runs `run_collect`; prints a summary (status, new, seen, each problem); if status ≠ ok and a webhook is set → `send_discord(format_alert(report))`. **Exit code:** `1` if status is `failed`, else `0`.
  - `runs [--limit N]` — recent runs: id, started_at, status, new, seen, problems.
  - `jobs [--limit N]` — recent postings: first_seen, title, company, location, experience, url.
  - Invalid input (`ValueError` from `add_search`, unknown id) → message on stderr, exit `2`.

- [ ] **Step 1: Write the failing tests** (`settings` pointing at `tmp_path`; `capsys`):
```python
def test_init_example_adds_twelve_searches_once(tmp_path, capsys):
    assert main(["init", "--example"], settings=s) == 0 and "Added 12 example searches." in out()
    assert main(["init", "--example"], settings=s) == 0 and "Added 0 example searches." in out()

def test_search_add_list_remove(tmp_path, capsys):   # add "it support" --pages 3 → list shows it with 3; remove → list empty
def test_search_add_rejects_bad_pages(tmp_path):     # --pages 9 → exit 2
def test_collect_exit_code_follows_status(tmp_path): # injected fake source: healthy → 0; zero cards everywhere → 1
def test_collect_alerts_only_when_not_ok(tmp_path, monkeypatch):
    # webhook set; monkeypatch job_finder.cli.send_discord to record calls → healthy run: 0 calls; failed run: 1 call
def test_jobs_lists_new_postings(tmp_path, capsys):  # after a fake collect, output contains "IT Helpdesk munkatárs"
```
- [ ] **Step 2: Run to verify fail.** `uv run pytest tests/test_cli.py -v`.
- [ ] **Step 3: Implement** `logging_setup.py`, `cli.py`, update `__init__.py`.
- [ ] **Step 4: Run the full suite.** `uv run pytest -v && uv run ruff check . && uv run ruff format --check . && uv run pyright` → all green.
- [ ] **Step 5: First live run (user, on the Asus).**
  ```bash
  uv run job-finder init --example
  uv run job-finder search list
  uv run job-finder collect        # ~12 searches × ≤2 pages × 5 s ≈ 2 minutes
  uv run job-finder runs --limit 1
  uv run job-finder jobs --limit 10
  uv run job-finder collect        # second run: "New jobs: 0"
  ```
  Expected: first run status `ok` or `warning` (only for keywords with no results), new jobs > 0; second run new = 0; `logs/job-finder.log` exists. Paste output back; fix any real-world parse surprises (e.g. hybrid location text, "Ma" dates) by adding a fixture card + test first.
- [ ] **Step 6: Commit.**
```bash
git add src/job_finder tests/test_cli.py
git commit -m "feat: job-finder CLI with collect, searches, runs and jobs"
```

---

### Task 8: Daily schedule that survives a reboot

**Files:**
- Create: `deploy/systemd/job-finder.service`, `deploy/systemd/job-finder.timer`
- Modify: `README.md` (setup + schedule section), `CLAUDE.md` (Project status → real architecture; commands)

**Unit contents (pinned values):**
- `job-finder.service`: `Type=oneshot`, `WorkingDirectory=%h/projects/job-finder`, `ExecStart=<absolute path of uv> run --frozen job-finder collect` (path from `command -v uv`, written by the user at install time), `Nice=10`.
- `job-finder.timer`: `OnCalendar=*-*-* 07:00:00`, `RandomizedDelaySec=10min`, `Persistent=true`, `[Install] WantedBy=timers.target`.

- [ ] **Step 1: Write the unit files and README section** (install steps below, what each command/flag does, how to read `journalctl --user -u job-finder`, limitations: one source, terms checked on <date from Task 1>).
- [ ] **Step 2: Install on the Asus (user).**
  ```bash
  mkdir -p ~/.config/systemd/user
  cp deploy/systemd/job-finder.* ~/.config/systemd/user/   # then set the uv path in ExecStart
  systemctl --user daemon-reload
  systemctl --user enable --now job-finder.timer
  loginctl enable-linger "$USER"     # user timers run without being logged in (may ask for sudo)
  systemctl --user list-timers job-finder.timer
  ```
  Expected: timer listed with the next 07:xx trigger.
- [ ] **Step 3: Manual trigger.** `systemctl --user start job-finder.service && journalctl --user -u job-finder -n 30 --no-pager` → summary printed, `job-finder runs --limit 1` shows the new run.
- [ ] **Step 4: Reboot test.** `sudo reboot`; after boot, without logging in to a desktop session, SSH in and run `systemctl --user list-timers job-finder.timer` → still scheduled. Next morning: `uv run job-finder runs --limit 2` shows the automatic run; if the laptop was off at 07:00, `Persistent=true` runs it at boot.
- [ ] **Step 5: Alert test (optional, if a webhook is configured).** Use a throwaway DB so the real one is untouched: `JOB_FINDER_DB=/tmp/alert-test.db uv run job-finder search add xqzvwnonexistentjob && JOB_FINDER_DB=/tmp/alert-test.db uv run job-finder collect`. Expected: status `warning` ("All 1 searches returned no results.") and the message arrives in Discord. Then `rm /tmp/alert-test.db*`.
- [ ] **Step 6: Commit.**
```bash
git add deploy README.md CLAUDE.md
git commit -m "chore: systemd timer for the daily collect run and setup docs"
```

---

## Self-review notes

- Spec coverage (phases 1–4): reachability + ÁSZF gate → T1; source interface + profession.hu collector/parser + fixture tests → T2–T3; schema, migrations, dedup ingest, "second run adds nothing" → T4–T5 (+ T7 live); health check → T5; run log + alert → T6; survives reboot → T8. Spec items deliberately left for later plans are listed under Task 4's schema.
- Email-alert fallback source is **not** in this plan; it is built only if Task 1's gate says so (separate plan).
