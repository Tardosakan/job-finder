# CI and four kinds of tests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every push runs the five checks, browser E2E tests and benchmarks on GitHub
Actions; the existing tests are labelled unit or integration; the README explains it all.

**Architecture:** One workflow (`.github/workflows/ci.yml`) with three jobs. Test kinds are
pytest markers set in `tests/conftest.py` from one small function (`tests/kinds.py`); E2E
and performance tests live in their own folders and are left out of the plain
`uv run pytest`. The browser tests start the real `job-finder web` on loopback with a
made-up database and drive it with Playwright.

**Tech Stack:** GitHub Actions, `astral-sh/setup-uv`, pytest markers, pytest-playwright
(Chromium), pytest-benchmark, Locust.

**Spec:** `docs/superpowers/specs/2026-11-11-ci-and-test-kinds-design.md`

## Global Constraints

- Everything through `uv`; pytest-playwright and pytest-benchmark in the `dev` group,
  Locust in a `load` group; `uv.lock` committed with each dependency change.
- No real data or secrets in any test or in CI: no real ads, no live DB, no real alert
  email, no `.env`, no Anthropic key, no tailnet name. Nothing calls a job site or the AI.
- `uv run pytest` (check 1) keeps running only unit + integration, as fast as today.
- The web app's rules stay: loopback only, `Tailscale-User-Login` of an account, JSON
  same-origin POSTs, the schema check, its import bans. Tests go through them.
- CI: on push and pull request to `main`, and `workflow_dispatch`; Python 3.12;
  `uv sync --frozen`.
- Performance limits: about 3× the time GitHub's machine measures.
- The load test runs by hand only, never in CI.

## Review Focus

1. **A test that passes only on the author's PC** (reads `local/`, a font, the timezone,
   today's date) turns CI red on the first push: Task 1 runs the five checks in a fresh
   clone before writing the workflow.
2. **`uv run pytest` must not start a browser or a benchmark, and `uv run pytest tests/e2e
   -m e2e` must run them:** Task 2 pins both with counts.
3. **The E2E server not up yet, or left running after a failed test:** Task 4's fixture
   waits until it answers (with a time limit) and stops it in a `finally`.
4. **The service worker serving a cached page in the browser test:** Task 4 blocks
   service workers in the browser context.
5. **A slow GitHub machine making a benchmark fail at random:** Task 5 compares the mean,
   not the max, against limits set from CI's own numbers.

---

### Task 1: The five checks on GitHub

**Files:**
- Create: `.github/workflows/ci.yml`
- Modify: `README.md` (the badge under the title)
- Modify: any test that fails on a clean checkout (found in Step 1)

**Interfaces:**
- Produces: the workflow with job `checks`; Tasks 4 and 5 add jobs `e2e` and `performance`
  with `needs: checks`.

- [ ] **Step 1: Run the five checks in a fresh clone.**
  `git clone . <scratchpad>/ci-clone && cd <scratchpad>/ci-clone && uv sync --frozen`, then
  the five checks from CLAUDE.md, with `TZ=UTC` (GitHub's machines run in UTC).
  Expected: all pass. Any failure is a test that depends on the author's PC: fix the test
  (not the code) so it passes in both places, and run the five checks again in the repo.
- [ ] **Step 2: Write `.github/workflows/ci.yml`** with job `checks` on `ubuntu-latest`:
  checkout, `astral-sh/setup-uv` (cache on, `python-version: "3.12"`),
  `uv sync --frozen`, then the five checks as five named steps (names a reader
  understands: "Unit and integration tests", "Lint", "Format", "Types", "JavaScript
  syntax").
- [ ] **Step 3: Add the badge** under the README's title:
  `![CI](https://github.com/Tardosakan/job-finder/actions/workflows/ci.yml/badge.svg)`.
- [ ] **Step 4: Commit, then ask the author before pushing.** After the push:
  `gh run watch` (or `gh run list --limit 1`). Expected: `checks` green.

```bash
git add .github/workflows/ci.yml README.md   # plus any test fixed in Step 1
git commit -m "ci: run the five checks on every push"
```

### Task 2: Unit, integration, and the folders kept out of the plain run

**Files:**
- Create: `tests/kinds.py`, `tests/test_kinds.py`
- Modify: `tests/conftest.py` (a `pytest_collection_modifyitems` hook)
- Modify: `pyproject.toml` (`[tool.pytest.ini_options]`)

**Interfaces:**
- Produces: `kind_of(path: Path, module_source: str, fixtures: Collection[str]) -> Literal["unit", "integration", "e2e", "performance"]`
  in `tests/kinds.py`; markers `unit`, `integration`, `e2e`, `performance`.

The rule (decided): under `tests/e2e/` → `e2e`; under `tests/performance/` →
`performance`; else `integration` if the test uses a fixture in
`{"db", "db_path", "client", "v3_db_path"}` or its module's source contains any of
`open_db(`, `connect(`, `TestClient(`, `create_app(`, `subprocess`; else `unit`.

- [ ] **Step 1: Write the failing tests** in `tests/test_kinds.py`:

```python
def test_pure_function_test_is_unit():
    assert kind_of(Path("tests/test_places.py"), "from x import y", ["capsys"]) == "unit"

def test_db_fixture_makes_it_integration():
    assert kind_of(Path("tests/test_backup.py"), "", ["db", "tmp_path"]) == "integration"

def test_real_web_app_in_source_makes_it_integration():
    assert kind_of(Path("tests/test_api.py"), "c = TestClient(app)", []) == "integration"

def test_subprocess_makes_it_integration():
    assert kind_of(Path("tests/test_entry_point.py"), "import subprocess", []) == "integration"

def test_folders_win():
    assert kind_of(Path("tests/e2e/test_feed.py"), "open_db(", ["db"]) == "e2e"
    assert kind_of(Path("tests/performance/test_speed.py"), "", []) == "performance"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_kinds.py -v`. Expected: FAIL (no module).
- [ ] **Step 3: Implement `kind_of`**, and the hook in `tests/conftest.py` that adds
  `pytest.mark.<kind>` to each item (module source read once per module). In
  `pyproject.toml`: `markers` with one line each, and
  `addopts = "--strict-markers -m 'not e2e and not performance'"` (a later `-m` on the
  command line replaces it).
- [ ] **Step 4: Run and count.** `uv run pytest -q`: same count as before this task plus
  the new tests. `uv run pytest -m unit -q` + `uv run pytest -m integration -q` add up to
  that count, and neither is 0.
- [ ] **Step 5: The five checks, then commit.**
  `git commit -m "test: label every test unit or integration"`

### Task 3: E2E, the daily collect

**Files:**
- Create: `tests/e2e/test_collect.py`

**Interfaces:**
- Consumes: `cli.main(argv, *, settings, sources) -> int`; `EmailAlerts(mailbox_factory,
  parsers, *, apply, today)`; `FakeMailbox`, `TODAY` and the `_adapter` pattern from
  `tests/test_email_alerts.py`; `ALERT_PARSER`; `web_settings()` from `tests/test_web.py`.

- [ ] **Step 1: Write the test** `test_alert_email_becomes_ranked_jobs`:
  `init`, then `collect --no-enrich` with `sources={"email": <EmailAlerts over a FakeMailbox
  holding fixtures/alerts/search_alert.eml>}`, then `ranked`. Assertions:
  - each command returns 0;
  - collect prints `New jobs: N`, where N is the number of jobs `ALERT_PARSER` reads from
    the fixture (computed in the test, never typed in);
  - every one of those job titles appears in `ranked`'s output;
  - `collect` run a second time prints `New jobs: 0` (the same email is not counted twice).
- [ ] **Step 2: Run** `uv run pytest tests/e2e -m e2e -v`. Expected: PASS (it tests
  existing code; if it fails, the failure is a real finding: stop and report it).
  Also check it fails if the assertion is broken on purpose (change N by one), then undo.
- [ ] **Step 3: Check `uv run pytest -q` does not run it**, then the five checks, commit.
  `git commit -m "test: e2e for the daily collect from an alert email"`

### Task 4: E2E in a real browser

**Files:**
- Create: `tests/e2e/conftest.py` (the `server` and `phone` fixtures), `tests/e2e/test_phone.py`
- Modify: `pyproject.toml`, `uv.lock` (`uv add --dev pytest-playwright`)
- Modify: `.github/workflows/ci.yml` (job `e2e`)

**Interfaces:**
- Consumes: `make_db(path, *titles)`, `LOGIN`, `PREFS` from `tests/test_web.py` (PREFS
  hides "senior", boosts "linux").
- Produces: fixture `server -> str` (the base URL); fixture `phone -> Page` (a Playwright
  page at 412×915, `extra_http_headers={"Tailscale-User-Login": LOGIN}`,
  `service_workers="block"`, opened on the server's `/`).

The server: `make_db` with `"Rendszergazda", "Linux rendszergazda", "Senior Linux mérnök"`
in a temp folder; a free port; `subprocess.Popen([sys.executable, "-c", "import
job_finder; job_finder.main()", "web", "--port", port])` with `JOB_FINDER_DB` set; poll
`GET /` with the login header until 200 (10 s limit, then fail with the server's stderr);
`terminate()` + `wait()` in a `finally`.

- [ ] **Step 1: Write the tests** in `tests/e2e/test_phone.py`:
  - `test_feed_shows_the_best_job_first_and_hides_senior`: the top card's
    `.jf-card__title` is "Linux rendszergazda"; "Senior Linux mérnök" is nowhere on the page.
  - `test_swipe_right_saves_the_job`: drag the top card right by 60% of its width with
    `page.mouse` (down, several moves, up), wait for the decision POST's response
    (`page.expect_response`), open `/saved`: "Linux rendszergazda" is there.
  - `test_swipe_left_takes_it_out_of_the_feed`: drag left the same way, wait for the POST,
    reload `/`: the title is gone, and `/saved` does not list it.
  - `test_tap_opens_the_detail`: click the top card: a dialog with its title is visible.
- [ ] **Step 2: Install and run.** `uv add --dev pytest-playwright`,
  `uv run playwright install chromium`, `uv run pytest tests/e2e -m e2e -v`. Expected:
  PASS. Break one assertion on purpose to see it fail, then undo.
- [ ] **Step 3: Add job `e2e`** to the workflow (`needs: checks`): setup as in `checks`,
  `uv run playwright install --with-deps chromium`, `uv run pytest tests/e2e -m e2e`.
  On failure, upload Playwright's traces (`--tracing retain-on-failure`, then
  `actions/upload-artifact` of `test-results/`).
- [ ] **Step 4: The five checks, commit, ask before pushing; after the push, `e2e` green.**
  `git commit -m "test: e2e in a real browser: feed, swipes, detail"`

### Task 5: Performance

**Files:**
- Create: `tests/performance/seed.py`, `tests/performance/conftest.py`,
  `tests/performance/test_speed.py`, `tests/performance/locustfile.py`
- Modify: `pyproject.toml`, `uv.lock` (`uv add --dev pytest-benchmark`,
  `uv add --group load locust`)
- Modify: `.github/workflows/ci.yml` (job `performance`)

**Interfaces:**
- Consumes: `ranked_jobs(conn, profile_id, prefs, *, now)` (`rank/feed.py`);
  `my_account`, `PREFS`, `ME`, `web_settings` from `tests/test_web.py`; `card(n)`.
- Produces: `seed_jobs(path: Path, count: int) -> None` in `seed.py` (also runnable:
  `uv run python tests/performance/seed.py <db> <count>`), titles mixed so some hit
  "linux" and some "senior"; fixture `big_db -> Path` (module scope, 10,000 jobs).

- [ ] **Step 1: Write the tests** in `test_speed.py`, with `RANK_LIMIT_S = 10.0` and
  `FEED_LIMIT_S = 10.0` for now:
  - `test_ranking_10000_jobs(benchmark, big_db)`: `benchmark(ranked_jobs, …)`; the result
    has jobs; `benchmark.stats["mean"] < RANK_LIMIT_S`.
  - `test_feed_api_with_10000_jobs(benchmark, big_db)`: `benchmark` of a `TestClient` GET
    `/api/feed` with `ME`; status 200; `benchmark.stats["mean"] < FEED_LIMIT_S`.
- [ ] **Step 2: Run** `uv run pytest tests/performance -m performance`. Expected: PASS,
  with pytest-benchmark's table.
- [ ] **Step 3: Write `locustfile.py`**: one user class, header
  `Tailscale-User-Login: me@example.com`, one task GET `/api/feed`. Check it by hand:
  `seed.py` a 10,000-job DB, start `job-finder web` on it, and run
  `uv run --group load locust -f tests/performance/locustfile.py --headless -u 20 -r 5 -t 15s --host http://127.0.0.1:<port>`.
  Expected: 0 failures. Write the numbers into the Log below.
- [ ] **Step 4: Add job `performance`** (`needs: checks`):
  `uv run pytest tests/performance -m performance`. Commit, ask before pushing.
- [ ] **Step 5: Set the limits** from the CI run's means: each about 3× its mean, rounded
  up. Commit, push (ask first), green.
  `git commit -m "test: benchmarks for ranking and the feed, limits from CI"`

### Task 6: The README section and the docs

**Files:**
- Modify: `README.md` (a "Testing" section), `CLAUDE.md` (the E2E and performance
  commands next to the five checks), `docs/history.md`, `docs/roadmap.md` §8,
  `docs/architecture.md` (the `tests/` layout)

- [ ] **Step 1: The README's "Testing" section:** the four kinds, each in two or three
  plain lines (what it covers here, with one example, and its command); what CI runs and
  when; each performance limit in one line; the load test as a by-hand tool with its
  command and the numbers from Task 5's Log.
- [ ] **Step 2: The docs:** CLAUDE.md gets the two new commands (not added to the five
  checks); a `docs/history.md` entry; the roadmap marks this done.
- [ ] **Step 3: The five checks, commit, push (ask first).**
  `git commit -m "docs: the Testing section and CI in the docs"`

## Log

- 2026-11-11, built on branch `ci` (worktree). Task 1: the five checks passed in a fresh
  clone with `TZ=UTC` (1505 tests), so no test depended on the dev PC.
- Task 2: 733 unit + 777 integration = 1510; the unit tests take 3.6 s, the integration
  tests 23 s.
- Tasks 3–4: each E2E test was broken on purpose once and failed as expected.
- Task 5, dev PC means: ranking 10,000 jobs 0.67 s, `/api/feed` 0.75 s. Limits from CI:
  see below.
- Task 5, Locust: 1 phone, about 0.9 s per feed. Several at once slow each other down far
  too much: 2 → 2.2 s, 4 → 13 s each, 20 → none finish in 30 s. Threads ranking alone
  scale normally; `sys.setswitchinterval(0.0005)` changed nothing (so not the GIL convoy
  effect). Not fixed here (this plan adds tests only): roadmap §8, small open items, 9.
- Task 5: a uvicorn server stuck on "Waiting for background tasks" ignored SIGTERM; the
  E2E fixture now kills it after 10 s.
- First CI runs: run 1 failed on pyright (Locust only in the optional `load` group, so not
  installed on a clean machine) → `load` is now a default uv group. Run 2 failed on
  "Install Chromium": `ubuntu-latest` had become Ubuntu 26.04 and apt couldn't resolve
  the Ubuntu mirrors → all jobs pinned to `ubuntu-24.04`. Run 3 green.
- Limits from CI (Ubuntu 24.04): ranking mean 0.55 s → limit 2 s; feed mean 0.65 s →
  limit 2.5 s (3× is 1.97, rounded up with room for noisy shared machines). Run 4 and the
  merge run on `main` (`248854a`) green. E2E 5 tests in 9.5 s.
- Deferred minors (final review): `kinds.py` reads absolute path parts (a checkout under a
  folder named `e2e` or `performance` mislabels everything); the source scan mislabels a
  few tests (`cli.main` tests as unit, `test_email_alerts` and `test_kinds` as
  integration); the swipe waits for any POST, not the decision's; the addopts `-m`
  deselects a lone e2e node id unless `-m e2e` is given, and a user's own `-m` replaces
  the default; the E2E server's stdout pipe could fill after ~800 requests; CI runs twice
  on a same-repo PR.
- 2026-11-19: deferred minors handled by `docs/plan-minors-11-19.md` (see its Log).
