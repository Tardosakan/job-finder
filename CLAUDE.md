# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-11-17, the daily AI limit)

- **Live:** server `cf9a98c` (schema 20) on the Asus (rollback `224463b` with the backup
  `job-finder-2026-11-17.db`, schema 19). My account `default` has its own $5 a day.
  App `main` `4e8720e`, checked on the phone (rollback `1af40a1`). Details: the top of
  `docs/history.md`.
- **Done 2026-11-17:** the design for testers on iPhone
  (`docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, approved: the web app
  catches up with Android, HU/EN, My searches on profession.hu, ad reading for any
  field; no native iOS app, no Mac) and its Part 1, a daily AI limit per account
  (`docs/plan-daily-limit.md`, default $0.50, `job-finder account limit`).
- **To check:** the 07:00 cost message in Discord; top up the API credit; raise the
  monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`) before testers come.
- **Done 2026-11-17:** Part 0 (the login arrives for a shared-in user: a second phone on
  its own tailnet, account `tester`) and Part 2, Hungarian and English
  (`docs/plan-languages.md`; Me → Language, per account; `account add` makes `hu`).
- **Next:** Part 3's plan, step 1 first: the web's Settings page (pay period, language).
  Also mine, no code: results in the master CV.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11;
  My searches in the design is the exception).
- **Later (`docs/roadmap.md` §8):** the baseline profile (its own small design, any
  time) and 12's other leftovers (the title flying into the detail, shimmer); 13 the
  engineering notes.
- Deferred minors: the Logs of `docs/plan-android-step-20.md`, `docs/plan-android-step-21.md`
  (quick ones: a tap beside the growing shape reaches the Feed; `holdFor()` does nothing),
  `docs/plan-minors-17-19.md`, `docs/plan-filters-form.md` and `docs/plan-ci.md`;
  `convert_pay()` can round an exact half 10 Ft down (float); the cost message's 24 h
  credit window is off by an hour across a clock change, and a day with only non-credit
  failures says "$0.00" without naming them. The daily limit's: one request can overshoot
  it (checked before each); a refused added-job read says "Couldn't read the ad" and a
  refused filters draft says nothing (both as for the monthly cap); a refused mirror needs
  Retry by hand; no check on a negative env limit or `inf`; `account list` reads the
  limit twice.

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
  `enabled = true`; profession's stays on by my choice until the email-alert adapter works.
- The app stays field-neutral: boards to follow are profile config; the IT bias still in the
  prompt and the example profile is `docs/roadmap.md` §8 ("Not tech-specific").
