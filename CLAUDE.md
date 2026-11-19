# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-11-19, the deferred minors merged, not deployed)

- **Live:** server `b0e019b` on the Asus (rollback `8362893` = tag `v1.0.0`; schema 22):
  `anthropic` 2.8.0, its real API call still unproven until the night run. App `a637ed3`
  on the phone (release variant). `.env`: monthly AI cap $10.
- **Merged on `main`, not pushed or deployed:** server `4cfe99e` and app `bb89b5e`, the
  deferred minors (`docs/plan-minors-11-19.md`, no schema change): a batch that can't
  start reads live; limits count the request's likely cost; a bad `.env` limit stops the
  CLI with one line; the worker resends a mirror or filters draft the daily limit refused
  the day before (Filters says why it's empty); the cost message survives a clock change;
  exact pay rounding; test-kit and CI fixes. App: Undo eases the covered card back.
- **Next (the author, one at a time):**
  1. Asus, from `/srv/job-finder`: `uv run job-finder runs --limit 3`: the night run
     `ok`, `AI facts` above 0, `failed 0, errors 0` (proves `anthropic` 2.x). If the AI
     calls fail: roll back to `8362893` (`git checkout`, `uv sync --frozen`, restart web
     and worker).
  2. Asus: `uv run job-finder runs --limit 200 | grep -i refused`: was profession.hu ever
     blocked? (No output: never.)
  3. Deploy the minors: push `main` here, then on the Asus `git pull`, `uv sync --frozen`,
     restart web and worker (no migration).
  4. App: build the release and check Undo on the phone (the covered card shrinks back in
     250 ms). App lint fails on `main` too: `local.properties:12` wants `C\:/` in
     `storeFile`.
  5. The iPhone check (Add to Home Screen, notch, no zoom on a field, Open PDF → Done, the
     photo picker); then testers.
- **Graph update postponed:** `graphify-out/graph.json` is the pre-merge graph; run a full
  `/graphify .` later (`--update` would think the files are done; a forced write may be
  needed).
- **Cost estimate (from `ai_calls`):** an ad read about $0.00023 with the batch and
  caching, a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026
  each; swiping is free. No ad-text trimming (not worth it, decided 2026-11-19).
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- Deferred minors left: a block on one keyword still stops the whole profession.hu
  source (kept: stopping is the polite answer to a block); the "Final: minor" lines and
  the four app items in `docs/plan-minors-11-19.md`'s Log.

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
