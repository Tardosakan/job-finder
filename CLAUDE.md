# CLAUDE.md

Guidance for Claude Code in this repository. Loaded every session, so keep it short:
history, deploy records and rollback targets go in `docs/history.md` (newest first), the
module map in `docs/architecture.md`, details in the plans (`docs/plan-*.md`).

## The project

A personal job finder: a daily collector (profession.hu and other job sites, job-alert emails, ATS boards) reads
each new ad (ad page or feed + Claude Haiku facts) and ranks jobs by per-profile preferences;
a phone PWA over Tailscale shows them as swipe cards. It runs on the Asus home server
(`docs/plan-deploy-asus.md`).

## Where we are (2026-12-19, app cleanup after a tool review)

- **Live:** server `724c763` on the Asus since 2026-12-17 19:44 (schema 26; tests 3127 on
  this PC and CI, not run on the Asus). App `6bf3c40` on the phone (release), checked there.
  Both repos pushed. `.env`: AI cap $10, `JOB_FINDER_TRANSLATE=subscription`,
  `JOB_FINDER_MAX_DETAILS=1000`.
- **Rollback, server to `0cc9fc6`** (web and worker stopped): `DROP TABLE posting_briefs;
  PRAGMA user_version = 25;`, or restore
  `/srv/job-finder-backups/before-saved-search-2026-12-17.db`. **App to `afe74e9`:** works
  with this server as it is.
- **Done today (app only, no server change):** a review with tools (Android Lint, detekt,
  Semgrep, gitleaks, PMD's copy check): no secrets, no security findings. Then 8 commits:
  one shared `attempt()` for three Settings ViewModels, backup off (`allowBackup="false"`,
  both rule files exclude all), small library updates, and the long screens split
  (`AppNav` 232 → 68 lines, `FeedScreen`, `SavedScreen`, `CardStack`, `MasterCvScreen`).
  Checked on the phone over adb (screenshots) and by me: swipe + Undo, Pay, the tick.
- **Waiting (app):** Kotlin 2.5 and AGP 9.5; Compose BOM 2026.12 needs compileSdk 37.1. The
  release build warns `Startup class not found` (the baseline profile is old; harmless).
- **Install from WSL:** phone on USB, then `cmd.exe /c gradlew.bat installRelease` in the
  app folder (adb: `/mnt/c/Users/laube/AppData/Local/Android/Sdk/platform-tools/adb.exe`).
- **First: check the night runs of 12-18 and 12-19** (`uv run --frozen job-finder runs
  --limit 3` on the Asus): were the 155 waiting Dev Radar ads read?
- **Then plan:** a nightly search of profession.hu's IT category (4 of 20 wanted jobs were
  never collected: their names aren't searched). No code before the plan.
- **Maybe later:** the same tool review for the server (vulture found only false alarms in
  a first look: FastAPI routes and pydantic validators).
- **Offered, not decided:** read 20 of the 263 ads that mention money but have no stored
  salary, to see if the salary reading misses some.
- **Small, open:** "beszerzési tanácsadó" and "software implementation specialist" for
  `jobs.toml`; "Middle" in a title doesn't count as medior. Maybe: the AI records "student
  status required" apart from internships (a prompt change).
- **Sites:** Himalayas and Jobicy on since 12-16, only in the Asus `sources.toml` (off:
  `enabled = false`; copy without them: `sources.toml.before-remote`). Rollback to code
  older than a site: also take its `[sources.…]` block out. dreamjob.hu and cvonline.hu
  are forbidden by their terms, on by my choice. Next sites: No Fluff Jobs (how to read
  past 100 is unsolved); workly.hu and Zyntern (terms and size not checked). Not
  LinkedIn/Indeed; no alert emails.
- **Known:** a town in the title ("… - Kecskemét", cvonline.hu) or a job in three towns
  (ALDI, Dev Radar) shows as several cards. Dev Radar cuts long ads at 4,000 characters.
- **Mine, in the app:** Filters hidden words `lakatos`, `hegesztő`.
- **Left as it is by choice:** the degree rule (MATE without an end year counts as a degree).
- **Rough KSH fits** (figures only a guide): compliance 2521, operations manager 1329,
  field service 7342.
- **Not yet checked on the phone:** a CV approved by itself; the tidier Settings.
- **This PC's API key is rejected (401):** paid AI commands work only on the Asus.
- **Mine, outside the code:** CV/LinkedIn say "about 2,800 tests"; the master CV says
  "Microsoft 365 (World…": Word; profession.hu salary (nettó ~600 000); a profile photo.
  Results in the master CV.
- **Graph:** current at `724c763` (server); today changed only the app repo. In an update,
  read **all** the code files again (free), not only the changed ones.
- **Free CV test:** `local/preview_cv.py --free <decision ids>` (subscription, no API cost).
- **On hold until I say:** testers (`docs/testers.md`) and raising the AI cap; more
  notifications (roadmap §8 item 10).
- **Left** (`docs/plan-minors-11-19.md` Log): four phone checks and four "Final: minor" lines.
- **Some day:** split `create_app()` (`web/app.py`) into `APIRouter`s per area.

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
  (`extract/ai.py`), re-read with
  `job-finder enrich --reread --limit 200` (without `--reread`, ads read with a version in
  `STILL_GOOD` are left alone; empty that list when old facts are wrong), then run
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
