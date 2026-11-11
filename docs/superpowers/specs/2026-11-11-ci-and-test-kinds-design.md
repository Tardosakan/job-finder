# CI and four kinds of tests

Date: 2026-11-11. Status: design, waiting for approval.

## Why

Mostly for the portfolio (roadmap §8, item 1, the README write-up), and so the author
learns how CI and the kinds of tests work. Nothing is broken today that needs it: the five
checks run by hand before every commit and catch what they should.

What a recruiter or hiring manager should see on the GitHub page, in the author's words:
**"the tests run automatically and pass, and it works like a real-life app."**

## Today

- 1513 pytest tests, unit and integration mixed in `tests/` (many use a real SQLite file
  through the `db` fixture, or the real FastAPI app through `TestClient`). Nothing labels
  which is which.
- No CI: no `.github/workflows/`. The five checks (CLAUDE.md) run only on the author's PC.
- No browser tests, no performance tests.

## Goals

1. **CI on every push** (GitHub Actions): a fresh Ubuntu machine runs the five checks,
   then the E2E and performance tests. A red or green result per push on GitHub, and a
   status badge at the top of the README.
2. **The existing tests labelled** unit or integration, so `uv run pytest -m unit` and
   `-m integration` work and the README can say what each covers. Nothing is moved or
   rewritten.
3. **E2E tests:** a few, for the paths that matter most, run like a user would:
   - **The phone app:** the real `job-finder web` server on loopback, a real browser
     (Playwright, Chromium) at phone size. Made-up jobs; the feed shows them in rank
     order; swiping a card right puts the job in Saved; a left swipe takes it out of the
     feed; opening a card shows its detail.
   - **The daily collect:** a committed fake alert email goes in, the collect runs, and the
     job comes out stored and ranked for the profile.
4. **Performance tests:**
   - **Benchmarks** (`pytest-benchmark`): ranking 10,000 made-up jobs, and the feed request
     (`/api/feed`) over a database of 10,000 jobs. Each has a time limit; a change that
     makes it much slower fails CI.
   - **A load test** (Locust): many phones opening the feed at once, against a local
     server. Run by hand, not in CI (see below).
5. **A "Testing" section in the README:** the four kinds, what each covers here, how to
   run each, what the performance limits mean, and the badge.

## Non-goals

- **Deploying to the Asus from GitHub (the "CD" half).** It would need a way from GitHub
  into the Asus over Tailscale, and it would change the live app without the author.
  *My call;* its own step later, if wanted.
- **Making the repo public.** Later, by the author, after the cleanup the roadmap lists
  (real alert names in `tests/fixtures/alerts/` and `docs/plan-phase-8a-2.md`). Until then
  the runs and the badge are visible only to the author.
- CI for the Android repo (`job-finder-android`): a later step.
- More tests for coverage's sake, or a coverage percentage.

## Anti-goals (a failure even if it works)

- **Flaky CI.** A red run with nothing wrong teaches the author to ignore red, and looks
  worse to a recruiter than no CI. Hence: limits with wide headroom, no sleeps for timing,
  Playwright's own waiting, the load test outside CI.
- **Real data or secrets in CI.** No real ads, no copy of the live DB, no real alert email,
  no `.env`, no Anthropic key, no tailnet name. Every test runs without network access to
  job sites or the AI.
- **Slower daily checks.** `uv run pytest` (check 1) stays the fast run it is today; the
  E2E and performance tests are separate commands.
- **Breaking the web app's rules to make it testable** (loopback only, the login header,
  CSRF, schema check, the imports it may not make). The tests go through those rules, not
  around them.

## Constraints

- Everything through `uv`; new tools go in the `dev` dependency group (Locust in its own
  group, `load`, since it is large and only run by hand). `uv.lock` committed with them.
- The web app needs a `Tailscale-User-Login` header that belongs to an account: the E2E
  browser sends one (Playwright's extra HTTP headers) for an account the test creates.
  POSTs stay JSON and same-origin, as the real page sends them.
- The collect E2E must not touch IMAP or job sites: the mailbox is a stand-in that serves
  the committed `.eml` file, through the existing `Mailbox` protocol
  (`sources/email_alerts.py`). Ads are not read by the AI (`--no-enrich`, or the same
  thing in code).
- GitHub's free private-repo minutes (2000 a month): one run should take a few minutes.

## How it fits together (the decided parts)

- **Workflow:** `.github/workflows/ci.yml`, on push and pull request to `main`, and by hand
  (`workflow_dispatch`). Jobs: `checks` (the five checks), then `e2e` and `performance`.
  Uses `astral-sh/setup-uv` with its cache, and `uv sync --frozen` on Python 3.12, the
  Asus's version (`docs/plan-deploy-asus.md`). *My call.*
- **Labels:** `unit` / `integration` are pytest markers set automatically in
  `tests/conftest.py`: a test that uses a real database, the web app or a subprocess is
  integration, the rest unit. *My call:* automatic, so new tests are labelled without
  anyone remembering to.
- **Where the new tests live:** `tests/e2e/` and `tests/performance/`, left out of the
  plain `uv run pytest` run; each has its own command, shown in the README and CLAUDE.md.
- **Performance limits:** measured on GitHub's machine first, then set to about three times
  the measured time. *My call;* each limit gets one line in the README.

## Left to the builder

- How the E2E test seeds the made-up jobs (the existing `factories.py`, or the CLI) and how
  it starts and stops the server (a free port, wait until it answers).
- Whether the browser swipes by dragging or by the card's buttons, as long as it is what a
  user can do.
- Any test that only passes on the author's PC (a file under `local/`, a font, the clock):
  fix it so it passes on a clean checkout.
- The order of the steps, and the plan file, `docs/plan-ci.md`.
