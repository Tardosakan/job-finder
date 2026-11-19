# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-11-19 01:10, `main` deployed, `anthropic` 2.x waits for a real call)

- **Live:** server `main` `b0e019b` on the Asus since 2026-11-19 ~01:00 (rollback
  `8362893` = tag `v1.0.0`; schema 22, no migration): `anthropic` 2.8.0 (API version
  2026-10-21; no code change needed), the minor-and-patch group. 2576 tests passed on the
  Asus; web and worker restarted. App `main` `a637ed3` on the phone as the **release**
  variant. `.env`: monthly AI cap $10.
- **Not yet proven:** a real API call on `anthropic` 2.x. `uv run job-finder enrich
  --limit 1` read 0 ads (nothing unread, 78 skipped by card rules), so no call was made.
  The night run (01:00, started on the new code) is the test.
- **Done 2026-11-18/19 night:** `main`'s CI was red (one unformatted test); two WebKit
  e2e tests read an animation too early (now sample every frame / wait for the grow);
  the e2e job runs in Playwright's image (tag = Playwright in `uv.lock`), so no apt
  (WebKit ~4 min, was 15–30+); Dependabot #1–#7 merged; #8 (Python 3.15) closed and
  Dependabot skips new Python minors/majors for the Docker image.
- **Next (the author, Asus window):** in the morning `uv run job-finder runs --limit 3`:
  the night run `ok`, `AI facts` above 0 with `failed 0, errors 0` (proves `anthropic`
  2.x), no "end after 05:30" warning. On the Asus every command is `uv run job-finder …`
  from `/srv/job-finder`. If the AI calls fail: roll back to `8362893` (`git checkout`,
  `uv sync --frozen`, restart web and worker). Then the iPhone check (Add to Home Screen,
  notch, no zoom on a field, Open PDF → Done, the photo picker).
- **Then:** testers (IT after the iPhone check; others can come, the 3c checks pass).
- **Cost ideas left:** trimming the ad text (the fact checks now allow it).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the lists in the history
  entries "Batch ad reads deployed" and "Where we are (the daily AI limit)" (batch
  errors, `convert_pay()` rounding, the cost message's window, the daily limit's, the
  Logs of five plans).

## Setup and commands

All tooling runs through `uv` (dev tools live in the `dev` dependency group and install by default on `uv sync`).

```bash
uv sync                          # create/update .venv from uv.lock
uv run job-finder --help         # the CLI
uv add <pkg>                     # add a runtime dependency (updates pyproject.toml + uv.lock)
uv add --dev <pkg>               # add a dev dependency
uv run pytest tests/test_x.py::test_name   # run a single test
```

## The five checks

Before every commit, all of these must be clean:

```bash
uv run pytest
uv run ruff check .              # add --fix to autofix
uv run ruff format --check .     # `uv run ruff format .` to fix
uv run pyright
sh -c 'for f in src/job_finder/web/static/*.js; do node --check "$f" || exit 1; done'
```

The end-to-end and performance tests are not among the five (they are slower; CI runs them
on every push): `uv run pytest tests/e2e -m e2e` and
`uv run pytest tests/performance -m performance`. Plan: `docs/plan-ci.md`.

`node --check` takes one file per call (extra arguments go to the script), hence the loop that
stops at the first error.

## How I like to work

- When a task or plan is finished, committed and pushed, remind me to run `/clear`, and first
  offer to write a short 'where we are' note. The note replaces "Where we are" above; the
  old one moves to the top of `docs/history.md`.
- After each finished phase, run /graphify . --update so the graph stays current. Its doc
  reader subagents run on Haiku (`model: "haiku"`), and `docs/history.md` stays out of the
  graph (excluded in `graphify-out/.graphify_build.json`): both keep the token cost down.
- Plans mark some functions as mine ("your function"): prepare the signature, docstring and
  tests, and I write the body. Written by me so far: `place_verdict()`, `_block_fields()`,
  `mismatches()`, `_role_family()`, `ad_age()`, `parse_card_salary()`; in Kotlin `greeting()`,
  `signOf()`, `signed()`, `baseUrl()`.
- Link the plan docs instead of repeating them.
- Answer in plain, simple words, short. Result first.
- When I need to do something: one step at a time, say which window
  (Claude Code / WSL / VS Code / Asus / PowerShell), and explain each command.
- Compare new Python things to C#, except in the code I write myself ("your function"):
  there, explain it for a beginner (each building block, a small example), no C#.
- No Insight boxes unless I ask.

## Rules

- Source lives under `src/job_finder/`; with the src layout, run things through `uv run`
  rather than executing files directly.
- Commit `uv.lock` together with any dependency change.
- Keep `.env` (secrets), `*.db` and `logs/` out of the repo (`.gitignore` covers them).
- Never write the real tailnet name into the repo: docs use `<tailnet>`.
- Real ads never go into the repo. Changing the extraction prompt: bump `PROMPT_VERSION`
  (`extract/ai.py`), re-read with `job-finder enrich --limit 200`, then run
  `uv run python local/fact_checks.py` (a git-ignored check set of known tricky ads in my own
  DB). Add a check for every prompt fix.
- Schema changes are new numbered migrations in `db/migrations/`. Only the CLI migrates;
  `web` and `backup` don't, and `web` refuses an old schema and a non-loopback `--host`.
- The web app: every request needs a `Tailscale-User-Login` that belongs to an account
  (`job-finder account login`), and it sees only that account's data; POSTs must be JSON and not cross-site (CSRF); GETs open the DB `query_only`. It never imports
  `enrich`, `pipeline`, `extract.ai`, `cv.ai`, `cv.pdf`, `cv.render` or `worker`, and nothing but the
  registry imports adapter modules (tests enforce both). CV work goes through
  `ai_requests` rows that only `job-finder worker` (its own unit) acts on. Bump `sw.js`'s `CACHE` when `offline.html` changes; CSS/JS links go
  through `static_url()`.
- Fetching stays polite: honest `USER_AGENT`, `PoliteFetcher` (≥ 5 s spacing).
  profession.hu's ÁSZF VI.1 forbids scraping: a forbidden adapter runs only with
  `enabled = true`; profession's stays on by my choice, and searches every name of every
  job the accounts picked in My searches (at most 15 jobs each, 2 pages), spread over the
  night run (timer 01:00, searches end by 05:30, `collect --night`; 2026-11-18).
- The app stays field-neutral: boards to follow are profile config; the IT bias still in the
  prompt and the example profile is `docs/roadmap.md` §8 ("Not tech-specific").
