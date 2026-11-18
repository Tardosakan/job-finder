# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-11-18 evening, the job list merged; three branches waiting)

- **Live:** unchanged, server `88d33c7` (schema 20) on the Asus (rollback `a19332f`).
  App `main` `f7a551d` on the phone (rollback `4e8720e`). Details: `docs/history.md`.
- **Merged, NOT deployed:** one job list in My searches (server `main` `0eda7a5`, schema
  21; Android `main` `a3fecf7`; design `docs/superpowers/specs/2026-11-18-job-list-design.md`,
  plan `docs/superpowers/plans/2026-11-18-job-list.md`). Fresh review done, its 4
  important findings fixed (feed speed with 15 jobs, loose names, found-by spares −8
  only, backup at 00:30).
- **Deploy it (the author):** server and app the same day; reinstall the units (backup
  00:30, `collect --night` 01:00); `job-finder jobs migrate` (read the dry run: disabled
  searches, any hand-written `role_families` file), then `--apply`. Expect one re-read of
  the open ads (the family hash leaves the prompt version).
- **Branches waiting for my merge** (each reviewed by a fresh reviewer, fixes in, pushed):
  server `feat/engineering-notes` (worktree `../job-finder-eng`: pip-audit + Dependabot,
  4 vulnerable packages upgraded incl. pypdf 6→7, nosniff + Referrer-Policy, JSON logs,
  `job-finder restore-drill` + monthly timer + `docs/restore.md`); server
  `feat/prompt-caching` (worktree `../job-finder-cache`: 1 h cache mark on the ad
  reader's system prompt, migration 0022, cache tokens priced everywhere; after a live
  run `job-finder usage --days 1` should show reads > writes); Android
  `feat/motion-shimmer` (shimmer placeholders, the title flying Feed → detail; check a
  long title on the phone). Both server branches touch `cli.py`: merge one, rebase the other.
- **Next (the author):** the iPhone check (Add to Home Screen, notch, no zoom on a field,
  Open PDF → Done, the photo picker); top up the API credit, then the 3c fact checks
  (`job-finder enrich --limit 200`, `uv run python local/fact_checks.py`, checks for two
  non-IT ads); raise the monthly cap (`JOB_FINDER_AI_MONTHLY_CAP_USD`, ~$10–15).
- **Then:** testers (IT after the iPhone check, others after the 3c checks).
- **Cost ideas left:** trimming the ad text (needs the fact checks).
- **Cost estimate (from `ai_calls`):** an ad read $0.0006 before the batch (about half
  now), a tailored CV $0.015 on Opus (less on Sonnet), CV import/translate ~$0.026 each;
  swiping is free.
- **On hold until I ask:** more notifications (roadmap §8 item 10), more sources (item 11).
  Also mine, no code: results in the master CV.
- **Later (`docs/roadmap.md` §8):** the baseline profile (needs the phone); 13's (5)–(9)
  and the README checklist; the CI audit on a weekly schedule.
- Deferred minors from the job list: `job-finder show` ranks without `found_by`; no
  warning when the night's pages don't fit by 05:30; `pace()` slows every source on the
  shared fetcher; `jobs migrate` takes disabled searches and doesn't warn about a
  `role_families` file; no test of two accounts sharing a keyword; the double +3/−8
  until migrate runs.
- Deferred minors: `test_settings_speaks_hungarian` checks one word; the history entries
  "Batch ad reads deployed" and "Where we are (the daily AI limit)"; from the Filters form:
  a field loses focus after a refused save (the iPhone keyboard closes), "more than one
  rule" shows with 0 hidden, "angol" beside "English" saves and reloads for nothing,
  every field allows 60 characters (server: 80 for a place, 40 for a language); from
  Saved/Applied: a failed List save hides the earlier decision's message, the per-account
  detail test checks only the fallback title, Saved's group and row headings are both
  `<h2>`, Back from an added job's detail reloads Saved at the top, that page's double
  side padding; from the CV: contact/summary save field by field (a refused second field
  leaves the first saved), "nothing changed" compares with the page as loaded. From the
  iPhone design: My searches (web and app) keeps a chip after a 404 remove, its cap
  check isn't under `BEGIN IMMEDIATE`, disabled CLI searches count toward the 5; a block
  on one keyword still stops the whole source; Discord alerts don't set
  `allowed_mentions`; the photo JPEG loop steps once below 0.3, no redraw when the crop
  dialog resizes, a failed encode says "offline"; "too long" on Add counts UTF-16
  units; a tap in the card's left 24 px doesn't open it; the zoom test misses the CV
  edit, tailored CV and Saved heading pages; `ai.py`'s version comment stops at v5,
  `docs/usage.md` doesn't list `qualifications_*`; on Android 8–12 notifications use
  the phone's language; Android's "added" line stays after a later refusal; the AppCompat
  DayNight theme makes the paste toolbar follow the phone's dark mode.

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
