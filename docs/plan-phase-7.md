# Phone Swipe App (Phase 7) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan slice by slice. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-19 · Decided in a design session between the user and Claude. Decisions marked *(Claude's call)* were proposed by Claude and accepted. Everything else is the user's.

**Goal:** A small web app on the Asus, installed on the user's Android phone as a PWA and reached over Tailscale, that shows the ranked jobs as a swipe feed. Right swipe saves a job, left swipe drops it, and every swipe stores a snapshot of its ranking so the user can later tune `my-preferences.toml` from a mismatch report.

**Architecture:** FastAPI + Jinja2 templates + one small plain-JS swipe script. The feed query moves out of `cli._ranked` into a core module that the CLI and the web app share (the core stays a library, `docs/design.md` §5). Ranking is still computed on read with the existing `rank()`. The only new state is a `decisions` table plus `postings.first_run_id` (migration `0004`). The app listens on `127.0.0.1` only. `tailscale serve` publishes it over HTTPS on the tailnet. It runs as a third hardened system unit, `job-finder-web.service`.

**Tech Stack:** Existing (Python 3.12, uv, sqlite3, pydantic, pytest, ruff, pyright), plus `fastapi`, `uvicorn` and `jinja2` (add with `uv add`, commit `uv.lock`). Tests use FastAPI's `TestClient` (needs `httpx`, already a dependency).

**Spec:** `docs/design.md` §2, §5, §6 (`decisions`), §9 phase 7. This plan narrows phase 7 as recorded below: no preferences screen yet, and the Hidden pile is a tab with a single "rescue" action.

---

## Decisions and reasons

| # | Topic | Decision | Reason |
|---|---|---|---|
| 1 | App type | **PWA**, installed from Chrome on Android. Not native. | The user checks 10–20 new jobs once a day while online. A native app adds a build chain and an app store for nothing. Matches the design's non-goal "native app". |
| 2 | Offline | **Online only in v1.** When the Asus can't be reached, show a clear "Can't reach the Asus" screen with a retry button, **never an empty list**. Offline reading may come later. | An empty list would look like "no jobs today", which is the silent failure the design rules out. |
| 3 | Network | **Tailscale** on the Asus and the phone, so it works on home Wi-Fi and mobile data alike. **Never a router port. Never `tailscale funnel`.** | Reachable from anywhere without exposing anything to the internet. |
| 4 | Serving | App binds to **`127.0.0.1` only**. `tailscale serve` proxies `https://<asus>.<tailnet>.ts.net/` to it. *(Claude's call)* | Android installs a PWA and runs a service worker only over HTTPS. `tailscale serve` provides a real certificate with no TLS setup on our side. Loopback means even devices on the home Wi-Fi can't reach the app directly. |
| 5 | Asus DNS | `tailscale up --accept-dns=false` on the Asus. | Pi-hole runs on the Asus. Tailscale must not take over its resolver. |
| 6 | Auth | **No login of its own.** Tailscale membership is the gate. The phone has a screen lock. A lost phone is removed in the Tailscale admin console. | One user, own devices only. A password would add friction without adding real protection. |
| 7 | Defence in depth | Every request must carry a `Tailscale-User-Login` header equal to `ALLOWED_TAILSCALE_LOGIN` from `.env` (case-insensitive). A missing or different value gets **403**. A missing setting means the app **refuses to start**. | If something else on the tailnet ever reaches the app, it still serves only the user. The login stays out of git. *Limit:* the header can be trusted only because the app is on loopback, where only `tailscale serve`, or another process on the Asus itself, can reach it. That is why `web` refuses a non-loopback `--host`. |
| 8 | No costs from the phone | The app **reads ranked jobs and records decisions only**. It never runs collect, enrich, any AI call or any subprocess. No preferences editing in v1. The unit also blocks outbound network (`IPAddressDeny=any`) *(Claude's call)*. | Nothing the phone does can cost money or load profession.hu. Preferences stay in `my-preferences.toml` + `prefs import`. |
| 9 | Right swipe | **Interested** → the job goes to the **Saved** tab, which has the profession.hu link and a **Mark applied** button (sets `applied_at`). Ads are opened from Saved, never while swiping. *Changed 2026-10-19 (`docs/plan-phase-7-cards.md`): the detail view a tap opens also links to the ad; the card itself still doesn't.* | Swiping stays quick. Saved → applied is the minimum tracking until phase 9. |
| 10 | Left swipe | **Not for me** → this ad never shows again. Only this ad, not the company. | The same company may post a fitting job tomorrow. |
| 11 | Undo | One **Undo** for the last swipe. It **deletes** the decision row. It is refused once that job is marked applied. *(Claude's call, accepted)* | A thumb slip tells the tuning report nothing, so it should leave no trace. |
| 12 | Snapshot | Each decision stores the ranking **at that moment**: score, hidden flag, full reasons (action, points, text), `facts_source` (`ai`/`card`) and a **preference fingerprint**. Computed **on the server** at the moment of the swipe. *(fingerprint and facts_source: Claude's call, accepted)* | Weights will change. The report must compare what the user decided with what the ranker said *then*, and tell "weights changed since" from "facts were thin". |
| 13 | Weight tuning | **No automatic weight changes.** `job-finder swipes --mismatches` lists **rescues first**, then high-score left swipes, then low-score right swipes. The user edits `my-preferences.toml` by hand. | The user stays in control. A rescue proves a hide rule is wrong, which is the strongest signal. |
| 14 | CLI | `job-finder ranked` **skips swiped ads by default**. `--all` brings them back. *(`--all`: Claude's call, accepted)* | The CLI and the phone show the same remaining work. |
| 15 | Runs in progress | While a run is going, the feed and the Hidden tab **leave out postings first stored by that run**, shown with a note: "Today's run is still going. New jobs appear when it's done." Jobs from finished runs stay visible. A `running` run older than **2 hours** counts as crashed and is ignored. | A swipe on a card-only score that changes minutes later would put a wrong snapshot into the tuning data. The guard keeps a dead run from hiding jobs forever. |
| 16 | How "this run's postings" is known | New column `postings.first_run_id`, set when `upsert_cards` inserts a posting. The rule is `first_run_id = <id of a running run started < 2 h ago>`. *(Claude's call, accepted)* | `first_seen` holds only a date, so it can't be compared with a run's `started_at`. A run id says exactly "first seen after this run started" with no time maths, and works with two runs a day. Old rows (`NULL`) stay visible. |
| 17 | Hidden tab | A small **Hidden** tab: the same card component, showing the hide reason(s), with **one action: rescue** (swipe right or a button). The job goes to Saved and is recorded as a `like` with `hidden = 1` in the snapshot. | Wrong hide rules would otherwise never surface, because hidden jobs never reach the feed. |
| 18 | Concurrency with the 07:00 run | The app and the run share the DB. WAL means reads never wait, and the run commits after every search and every ad, so a swipe waits milliseconds at most (`busy_timeout = 5000`). **One fix:** the extractor must commit its `ai_calls` row before retrying an invalid answer (Slice 0). | Today, `_extract_one` logs the invalid attempt and then makes the second API call with that write still uncommitted, holding the write lock for seconds. |
| 19 | Migrations | Only the CLI migrates, and not every command: today `cli.main()` calls `open_db()` (which migrates) for **all** commands. `web` and `backup` must skip that. The web app opens the DB with `connect()` and **refuses to start** if `PRAGMA user_version` is not the latest. `backup` copies the DB as it is. *(Claude's call)* | A web process must never change the schema behind the timers' back, and a backup taken "before the migration" must really be the old schema. Migrating stays a deliberate deploy step (Slice 6, D3). |
| 20 | Card content | *Done 2026-10-19: `docs/plan-phase-7-cards.md` (new front, tap for a detail view).* Was: **Deferred.** The user is reading `ranked` daily this week and will bring notes. v1 cards show what `ranked` shows today. | Real use, not guesses, should decide what's on a card. |
| 21 | DB location on the Asus | Move the DB into its own folder, `/srv/job-finder/data/`. The web unit's only `ReadWritePaths` is that folder. *(Claude's call: realises "write access only for the DB and its -wal/-shm")* | SQLite deletes and recreates `-wal`/`-shm`, and creating a file needs write access to the folder. File-level `ReadWritePaths` would break once the `-wal` disappears. A folder holding nothing but the DB files keeps the write access exactly that narrow. |
| 22 | Process | `job-finder web`, **one uvicorn worker**, started from the venv's binary (not `uv run`). *(binary: Claude's call)* | One worker keeps SQLite writes and the snapshot logic simple. `uv run` may try to write `.venv`/cache, which the hardened unit can't. |
| 23 | Later (not v1) | Offline reading. Pi-hole as the tailnet's DNS server, giving the phone ad blocking on mobile data. Preferences screen. ~~Card-content redesign from the user's notes~~ (done, `docs/plan-phase-7-cards.md`). | Kept out to ship a small v1. |

---

## Global Constraints

- Every Global Constraint of `docs/plan-phase-1-4.md` and `docs/plan-phase-5-6.md` still applies. No network in tests. Each slice ends with `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pyright` clean, then a commit.
- **Build in slices, each working and committed:** 0 → 1 → 2 → 3 → 4 → 5 → 6. Don't start a slice before the previous one is committed.
- The **live DB is on the Asus** (`/srv/job-finder`). The dev PC's `job-finder.db` is an old copy, fine for clicking through, never the source of truth. The Asus changes **only** in Slice 6, by a manual `git pull` in the maintenance window. Until then, pushing to `main` changes nothing there.
- Web code imports from the core (`rank/`, `db/`). No SQL in route handlers beyond calls to `db/` functions.
- The web app **never** imports `enrich`, `pipeline`, `extract.ai`, `subprocess` or `httpx`. A test enforces this (Slice 1).
- Migration file `0004_decisions.sql`: `migrate._statements` splits on `;`, so **no semicolons inside SQL comments or strings**.
- Hungarian text comparison stays in Python (`casefold()`), as before.
- Decisions are personal rows: they carry `profile_id` (the default profile, `ensure_default_profile`).

## Review Focus

1. **The header check fails closed:** right login → 200, wrong → 403, missing → 403, `ALLOWED_TAILSCALE_LOGIN` unset → `web` exits with a clear message. It applies to *every* route, including static files, the manifest and the service worker. → Slice 1 `test_auth_*`.
2. **Snapshot honesty:** the snapshot is computed on the server from the current DB and preferences, never sent by the phone. → Slice 2 `test_snapshot_computed_server_side`.
3. **Feed rules:** swiped, hidden, closed, duplicate, running-run and 2-hour guard cases. → Slice 1 `test_feed_*`.
4. **Undo can't destroy tracking:** undo deletes only the profile's latest decision, and only while `applied_at IS NULL`. → Slice 2/3 tests.
5. **No write without intent:** GET requests never write. Only `POST /decisions`, `POST /decisions/{id}/undo` and `POST /decisions/{id}/applied` write.
6. **CSRF protection, two layers:** `tailscale serve` adds the login header to any request from the phone's browser, also one that another site triggers. (a) Every POST must be `Content-Type: application/json`, else **415**: a JSON POST can't be sent cross-site without a CORS preflight, which the app never answers. (b) A **POST** with `Sec-Fetch-Site: cross-site` gets **403**. Requests without the header (curl, tests) pass. GETs are not checked: they never write (point 5), and the installed PWA's first load from its home-screen icon arrived marked cross-site on the phone, so the old check on every request showed "Not allowed from another site" (bug found after deploy, 2026-10-19). Instead, every response, refusals included, carries `Content-Security-Policy: frame-ancestors 'none'` and `X-Frame-Options: DENY`, so no site can show the app in a frame and trick a tap (clickjacking). → `test_form_post_to_*`, `test_cross_site_post_refused`, `test_cross_site_get_allowed_but_not_framed`, `test_no_framing_on_refusals_too`, `test_own_pages_requests_still_work`.

---

## File Structure

```
src/job_finder/
  db/migrations/0004_decisions.sql   # decisions + postings.first_run_id (new)
  db/decisions.py                    # add/undo/applied/list decisions (new)
  db/postings.py                     # upsert_cards(..., run_id) sets first_run_id (modify)
  db/connection.py                   # + schema_version() helper (modify)
  db/migrate.py                      # + LATEST_VERSION (modify)
  pipeline.py                        # pass run_id to upsert_cards (modify)
  enrich.py                          # commit before an extraction retry (modify, Slice 0)
  rank/feed.py                       # ranked_jobs(): shared by CLI and web (new)
  rank/fingerprint.py                # prefs_fingerprint() (new)
  rank/report.py                     # mismatches() for the CLI report (new)
  web/__init__.py
  web/app.py                         # create_app(settings): routes, header check (new)
  web/templates/base.html, feed.html, saved.html, hidden.html, _card.html, offline.html
  web/static/swipe.js, app.css, sw.js, manifest.webmanifest, icon-192.png, icon-512.png, icon-maskable-512.png
  config.py                          # + allowed_tailscale_login, web_port (modify)
  cli.py                             # + web, swipes --mismatches; ranked --all (modify)
deploy/systemd/job-finder-web.service  # (new)
tests/
  test_decisions.py, test_feed.py, test_web.py, test_report.py, test_migrate.py (modify)
```

Static files are package data under `src/job_finder/web/`, so they ship with the installed package. Check that `uv_build` includes them (see the `examples/` TOML for precedent).

---

## Slice 0: Commit before an extraction retry

- [x] In `enrich._extract_one` (or `_log_call`), commit after logging an `invalid` attempt, before the next `extractor.extract` call.
- [x] Test `test_invalid_attempt_committed_before_retry`: a fake extractor whose second call checks, from a **second connection**, that the first `ai_calls` row is already visible (and that `BEGIN IMMEDIATE` succeeds there).
- [x] Commit: `fix(enrich): commit before retrying an invalid extraction`.

## Slice 1: Read-only feed

**Migration `0004_decisions.sql`** (all of it lands here, so the Asus migrates once):

```sql
-- Phase 7: swipe decisions with a ranking snapshot, and the run that first stored each posting.

ALTER TABLE postings ADD COLUMN first_run_id INTEGER REFERENCES runs (id) ON DELETE SET NULL;

CREATE TABLE decisions (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    posting_id INTEGER NOT NULL REFERENCES postings (id) ON DELETE CASCADE,
    swipe TEXT NOT NULL CHECK (swipe IN ('like', 'pass')),
    decided_at TEXT NOT NULL,
    score INTEGER NOT NULL,
    hidden INTEGER NOT NULL CHECK (hidden IN (0, 1)),
    reasons TEXT NOT NULL DEFAULT '[]',
    facts_source TEXT NOT NULL CHECK (facts_source IN ('ai', 'card')),
    prefs_fingerprint TEXT NOT NULL,
    applied_at TEXT,
    UNIQUE (profile_id, posting_id),
    CHECK (applied_at IS NULL OR swipe = 'like')
);
```

`reasons` is a JSON list of `{"action", "points", "text"}`, in `Ranking.reasons` order.

- [x] Migration + `test_migrate` update (user_version 4, both columns present). Export `LATEST_VERSION` from `migrate.py`.
- [x] `upsert_cards(conn, cards, *, seen_on, run_id)` sets `first_run_id` on **insert only**. `run_collect` passes its run id. Update the existing tests' calls.
- [x] `rank/feed.py`: move the loop from `cli._ranked` into `ranked_jobs(conn, profile_id, prefs, *, today, seen_days=7, now, include_swiped=False) -> FeedResult`. `FeedResult` has `visible`, `hidden` (each a list of `(row, JobView, Ranking)`, best score first, ties newest first) and `run_in_progress: bool`. Rules:
  - start from `active_postings` (not duplicate, not closed, not expired, `last_seen` within `seen_days`);
  - unless `include_swiped`, leave out postings with a decision for this profile;
  - running-run rule: find `runs` with `status = 'running'` whose `started_at` is less than 2 h before `now`. Leave out postings whose `first_run_id` is one of them, and set `run_in_progress = True`. Compare **parsed datetimes in Python**, not strings in SQL: `started_at` carries a UTC offset (`+02:00`/`+01:00`), so a string comparison breaks around a DST change.
- [x] `cli.main()`: commands declare whether they need a migrated DB (e.g. a `migrate=False` default on the subparser). `web` and `backup` don't, so they never call `open_db()`. Test `test_backup_does_not_migrate` (a v3 DB stays v3 after `backup`, and so does its backup copy).
- [x] `cli._ranked` uses `ranked_jobs`. Add `--all` (`include_swiped=True`). Output otherwise unchanged.
- [x] `config.py`: `allowed_tailscale_login: str | None` (`ALLOWED_TAILSCALE_LOGIN`), `web_port: int` (`JOB_FINDER_WEB_PORT`, default 8765).
- [x] `web/app.py`: `create_app(settings) -> FastAPI`.
  - Middleware: compare `Tailscale-User-Login` (casefold, stripped) with the setting, else `403` with a plain "Not allowed" body. Applies to every path.
  - One `connect()` per request (sqlite3 connections are per-thread), closed after the request.
  - `GET /` → feed: up to 30 visible cards + the "run still going" note when `run_in_progress` + an empty state ("That's all for now. N hidden.") + a one-line header with the last run's time and status *(Claude's call: a failed run shouldn't look like a quiet day)*.
  - Tab bar: Feed / Saved / Hidden (Saved and Hidden are placeholders until Slices 3–4).
- [x] `_card.html` (v1 content, to be replaced after the user's notes): title, company, place + work mode (from facts), score, top 3 reasons as `str(Reason)`, posted date, a small `card facts` marker when `facts_source == 'card'`.
- [x] `cli.py`: `job-finder web [--host 127.0.0.1] [--port N]`. Refuses a host other than `127.0.0.1`/`localhost`/`::1`. Refuses to start when `allowed_tailscale_login` is unset or `schema_version != LATEST_VERSION` (message: "run `job-finder init` to migrate"). Opens with `connect()`, never `open_db()`. Runs `uvicorn.run(app, host=..., port=..., workers=1, proxy_headers=False)`. Logs to stderr only (journal on the Asus): **no** `configure_logging(log_dir)`, since `logs/` is read-only for the web unit.
- Tests (`tests/test_feed.py`, `tests/test_web.py`):
  - [x] `test_auth_right_login_200`, `test_auth_wrong_login_403`, `test_auth_missing_header_403`, `test_auth_applies_to_static_and_sw`, `test_web_refuses_without_allowed_login`, `test_web_refuses_non_loopback_host`, `test_web_refuses_old_schema`.
  - [x] `test_feed_hides_swiped`, `test_feed_all_includes_swiped`, `test_feed_hidden_goes_to_hidden_list`, `test_feed_skips_closed_and_duplicates`, `test_feed_leaves_out_running_run_postings`, `test_feed_keeps_earlier_runs_while_running`, `test_feed_ignores_running_run_older_than_2h`, `test_feed_order_score_then_newest`.
  - [x] `test_web_never_imports_costly_modules`: import `job_finder.web.app` in a subprocess-free way (check `sys.modules` after a fresh import via `importlib`) and assert none of `job_finder.enrich`, `job_finder.pipeline`, `job_finder.extract.ai`, `anthropic`, `subprocess` were imported **by it**. *(If the stdlib or uvicorn pulls in `subprocess` itself, narrow the check to the job_finder modules plus `anthropic`.)*
  - [x] `test_get_routes_do_not_write`: `total_changes` is unchanged after every GET.
- [x] Commit: `feat(web): read-only feed behind the Tailscale login check`.

## Slice 2: Swipes and undo

- [x] `rank/fingerprint.py`: `prefs_fingerprint(prefs) -> str`, the first 12 hex digits of SHA-256 over the canonical JSON (sorted keys) of the **enabled** preferences' `label, match, action, weight, negate, on_card`. Order-independent. Disabling a preference changes it.
- [x] `db/decisions.py`: `add_decision(conn, profile_id, posting_id, swipe, ranking, facts_source, fingerprint, *, at) -> int`, `undo_last(conn, profile_id, decision_id) -> bool`, `latest_decision(conn, profile_id)`.
- [x] `POST /decisions` (JSON: `posting_id`, `swipe`. *Built:* JSON only, forms would need `python-multipart` and `swipe.js` sends JSON): recompute `job_view` + `rank` for that posting **now**, then store the snapshot. Responses: `409` if already decided, or if the posting is from a running run (stale page). `404` for an unknown or inactive posting. Returns `{decision_id}`.
- [x] `POST /decisions/{id}/undo`: deletes it only if it is the profile's latest decision and `applied_at IS NULL`. Otherwise `409`.
- [x] `swipe.js`: pointer events, drag the top card. Past ~30 % of the card width it flies off and POSTs. Below that it springs back. Buttons ✕ / ♥ / ↶ Undo do the same without gestures. On a failed POST the card comes back with a short error line. Undo puts the card back on top. No framework. *(Not tested yet: first real test on the phone in Slice 6.)*
- Tests:
  - [x] `test_like_stores_snapshot` (score, hidden=0, reasons JSON, facts_source, fingerprint), `test_snapshot_computed_server_side` (extra client fields are ignored), `test_second_decision_409`, `test_running_run_posting_409`.
  - [x] `test_undo_deletes_latest`, `test_undo_refuses_older_decision`, `test_undoed_job_back_in_feed`.
  - [x] `test_fingerprint_order_independent`, `test_fingerprint_changes_with_weight`, `test_fingerprint_ignores_disabled`.
- [x] Commit: `feat(web): swipe right/left with ranking snapshot, undo`.

## Slice 3: Saved and applied

- [x] `GET /saved`: likes, newest first. Each shows title, company, saved date, a link to the profession.hu ad (`target="_blank" rel="noopener"`), a **Mark applied** button or "Applied on <date>", and a "closed" label if `closed_at` is set. Saved shows closed ads too: they were the user's choice.
- [x] `POST /decisions/{id}/applied`: sets `applied_at` once (idempotent). `409` for a `pass`. *Built:* JSON response `{decision_id, applied_at}`, `404` for an unknown decision. The button POSTs with `fetch` (`static/saved.js`). *Closed:* `applied` and `undo` take no body, so a cross-site form POST reached them. Fixed with CSRF protection in the middleware, after the login check (see Review Focus 6).
- Tests: [x] `test_saved_lists_likes_only`, `test_mark_applied_sets_date`, `test_mark_applied_twice_keeps_first_date`, `test_applied_on_pass_409`, `test_undo_refused_after_applied`.
- [x] Commit: `feat(web): saved list with mark-applied`.

## Slice 4: Hidden tab and rescue

- [x] `GET /hidden`: `FeedResult.hidden`, same `_card.html`, with the hide reason(s) (the `✕` reasons) shown first. The running-run rule applies here too.
- [x] Rescue = swipe right or a **Rescue** button. Same `POST /decisions` with `swipe=like`. The snapshot naturally has `hidden=1`. Left swipe is disabled on this tab.
- Tests: [x] `test_hidden_tab_shows_reason`, `test_rescue_goes_to_saved_with_hidden_snapshot`, `test_pass_not_offered_on_hidden_tab` (the template has no pass control. The API itself doesn't need to forbid it). *Built:* every `✕` reason shows on a card, even past the top 3. A left drag on this tab springs back with "Hidden jobs can only be rescued" (fades after ~2 s). Rescue goes through the same CSRF middleware: `test_hidden_tab_behind_csrf_protection`.
- [x] Commit: `feat(web): hidden tab with rescue`.

## Slice 5: Mismatch report

- [x] `rank/report.py`: `mismatches(decisions, current_rankings, *, high, low) -> Report` with three sections in this order:
  1. **Rescues**: `like` with snapshot `hidden=1`.
  2. **High score, passed**: `pass` with snapshot score ≥ `high`.
  3. **Low score, liked**: `like`, not hidden, snapshot score ≤ `low`.
  Each line shows the snapshot score, the **current** score (recomputed with today's preferences, so the user sees whether an edit already fixed it), a `*` when the fingerprint differs from today's, `facts_source`, the reasons, and title + `#id`. *Built:* a hidden `pass` is never listed (the ranker hid it, the user agreed). `mismatches()` was written by the user. Current scores come from `feed.current_rankings()`, which re-ranks closed ads too.
- [x] Defaults *(Claude's call)*: `high` = 75th percentile and `low` = 25th percentile of all snapshot scores, overridable with `--high N` / `--low N`. With fewer than 10 decisions, print the report but say thresholds are rough. *Built:* `default_thresholds()` rounds `high` up and `low` down (same scores as the raw quartiles, since scores are whole numbers).
- [x] CLI: `job-finder swipes` (counts: liked, passed, rescued, applied) and `job-finder swipes --mismatches`.
- Tests: [x] `test_rescues_listed_first`, `test_high_pass_and_low_like_found`, `test_thresholds_default_to_quartiles`, `test_current_score_and_fingerprint_marker`, `test_no_decisions_message`.
- [x] Commit: `feat(cli): swipes report with ranking mismatches`.

## Slice 6: PWA, unit, Tailscale and deploy on the Asus

### 6a. PWA basics (dev PC)
- [x] `manifest.webmanifest`: `name` "Job Finder", `short_name` "Jobs", `start_url` "/", `display` "standalone", theme/background colours, icons 192, 512 and a 512 maskable (simple generated PNGs committed as files, no new dependency).
- [x] `sw.js`, served at `/sw.js` (scope `/`): on `install`, cache **only** `/offline` and the files it needs (its CSS, icon). On `fetch` for **navigations only**: try the network. On a network error **or** a 502/503/504 response (what `tailscale serve` returns when the app is down), return the cached offline page. Never caches feed data or API responses. Bump a `CACHE` version constant when `offline.html` changes, and delete old caches on `activate`.
- [x] `offline.html`: "Can't reach the Asus", a **Retry** button (`location.reload()`) and two hints: "Is Tailscale on on this phone?" and "Is the Asus switched on?". No other content.
- [x] Tests: [x] `test_manifest_served`, `test_sw_served_with_js_type_and_root_scope`, `test_offline_page_has_retry`. *Built:* `offline.html` is self-contained (inline CSS, no icon, no script file), so the service worker caches that one page and nothing else. It needs no DB (`test_offline_page_needs_no_database`). `tests/test_deploy.py` checks the unit's loopback `ExecStart`, port and hardening. The icons were drawn with stdlib `zlib`/`struct`. The wheel includes `web/templates` and `web/static` (checked with `uv build`).
- [x] Unit file `deploy/systemd/job-finder-web.service`:

```ini
[Unit]
Description=job-finder: phone web app (loopback only, published by tailscale serve)
Documentation=https://github.com/Tardosakan/job-finder
OnFailure=job-finder-alert@%n.service
After=network.target
# Restart a few times, then give up: only then does the unit fail and alert.
StartLimitIntervalSec=10min
StartLimitBurst=5

# A system unit, not a user unit: the Asus home folder is encrypted (eCryptfs) and
# unreadable until a password login, so nothing this needs may live under /home.
[Service]
Type=exec
User=tardos
Group=tardos
WorkingDirectory=/srv/job-finder
# The venv's own script, not `uv run`: uv may want to write .venv or its cache, and
# everything except the DB folder is read-only here.
ExecStart=/srv/job-finder/.venv/bin/job-finder web --host 127.0.0.1 --port 8765
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectHome=yes
ProtectSystem=strict
# Only the folder holding job-finder.db and its -wal/-shm (SQLite recreates those).
ReadWritePaths=/srv/job-finder/data
PrivateTmp=yes
# No outbound network: the app can't call the AI API or profession.hu even by mistake.
IPAddressDeny=any
IPAddressAllow=localhost

[Install]
WantedBy=multi-user.target
```

- [x] `uv run pytest` etc. clean. Commit: `feat(web): PWA manifest, offline page, web unit`. **Push.**

### 6b. Deploy on the Asus (user runs each step, pastes output, waits for the go-ahead)

*Status (2026-10-20):* D1–D8 done by the user (D8, the first real morning: 2026-10-20). Slice 6 is complete. What the deploy left on the Asus: `docs/plan-deploy-asus.md`, B11.

`$` lines are commands. "Expect" describes a good result. `sudo` only appears where something outside `/srv/job-finder` changes.

- [x] **D1. Tailscale on the Asus** (any time, doesn't touch job-finder)
```
$ grep UBUNTU_CODENAME /etc/os-release          # Mint 22.x → noble, Mint 21.x → jammy
$ CODENAME=<from above>
$ curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/$CODENAME.noarmor.gpg | sudo tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null
$ curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/$CODENAME.tailscale-keyring.list | sudo tee /etc/apt/sources.list.d/tailscale.list
$ sudo apt-get update && sudo apt-get install -y tailscale
$ sudo tailscale up --accept-dns=false           # prints a login URL: open it, sign in with your account
$ tailscale status && tailscale ip -4
```
Expect the Asus in the list with a `100.x.y.z` address. Pi-hole check: `dig @127.0.0.1 example.com +short` still answers, and `cat /etc/resolv.conf` is unchanged. **Admin console** (login.tailscale.com): Machines → the Asus → ⋯ → **Disable key expiry** (otherwise the node drops off the tailnet when its key expires, after 180 days by default). DNS page → **MagicDNS on** and **HTTPS Certificates enabled** (needed by `tailscale serve` and for the phone to resolve `*.ts.net`). Note the tailnet name (`<tailnet>.ts.net`).

- [x] **D2. Tailscale on the phone:** install Tailscale from the Play Store, sign in with the same account, leave "Use Tailscale DNS" on. Expect the phone in `tailscale status` on the Asus.

- [x] **D3. Maintenance window: migrate and move the DB.** Not between **06:25 and 07:40**: backup runs at 06:30, and collect starts at 07:00 plus up to 10 min random delay and takes ~12 min. The timers are stopped anyway.
```
$ sudo systemctl stop job-finder.timer job-finder-backup.timer
$ systemctl is-active job-finder.service job-finder-backup.service   # expect: inactive inactive (if "activating": wait, check again)
$ cd /srv/job-finder
$ uv run job-finder ranked | tail -1            # still the OLD code: note "N shown, M hidden" for the check below
$ uv run job-finder backup --dir /srv/job-finder-backups && ls -l /srv/job-finder-backups | tail -2
$ git pull && uv sync --frozen && uv run pytest -q | tail -1    # tests use temporary DBs, never the live one
$ install -d -m 700 data && mv job-finder.db data/ && ls job-finder.db-wal job-finder.db-shm 2>/dev/null
```
The backup runs **before** `git pull`: with the old code it can't migrate, so the backup is the version-3 database. Expect today's backup file, the tests passing and no `-wal`/`-shm` left over. Nothing has the DB open, so SQLite closed them cleanly. If they do exist, `mv` them into `data/` too.
```
$ nano .env                                      # JOB_FINDER_DB=/srv/job-finder/data/job-finder.db
                                                 # ALLOWED_TAILSCALE_LOGIN=<your Tailscale login, e.g. the Google address>
$ uv run job-finder init                         # migrates to version 4
$ uv run python -c "import sqlite3; print(sqlite3.connect('data/job-finder.db').execute('PRAGMA user_version').fetchone())"
$ uv run job-finder ranked | tail -1
$ test ! -e job-finder.db && echo "no stray db in the old place"
$ sudo systemctl start job-finder.timer job-finder-backup.timer && systemctl list-timers 'job-finder*'
```
Expect `(4,)`, the same "N shown, M hidden" as before, "no stray db", and both timers listed with their next run. **Rollback** if anything is off: stop the timers, `cp /srv/job-finder-backups/job-finder-<today>.db /srv/job-finder/job-finder.db`, put the old `JOB_FINDER_DB` back in `.env`, `git checkout <previous commit>` (on the Asus: `fee805e`), `uv sync --frozen`, start the timers.

- [x] **D4. Web unit**
```
$ sudo cp deploy/systemd/job-finder-web.service /etc/systemd/system/
$ sudo systemd-analyze verify /etc/systemd/system/job-finder-web.service   # silent when fine
$ sudo systemctl daemon-reload && sudo systemctl enable --now job-finder-web.service
$ systemctl is-active job-finder-web && journalctl -u job-finder-web -n 10 --no-pager
$ curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8765/                                          # expect 403
$ curl -s -o /dev/null -w '%{http_code}\n' -H "Tailscale-User-Login: <your login>" http://127.0.0.1:8765/  # expect 200
```

- [x] **D5. Publish on the tailnet**
```
$ sudo tailscale serve --bg 8765
$ tailscale serve status
```
Expect `https://<asus>.<tailnet>.ts.net (tailnet only)` → `proxy http://127.0.0.1:8765`. *Check:* Pi-hole's own web server may also use port 443. `tailscale serve` answers on the Tailscale address inside tailscaled, so normally there is no clash. If it reports one, use `--https=8443` and add `:8443` to the URL. *Deploy:* no clash, 443 works although `pihole-FTL` listens on `0.0.0.0:443`. The machine is named `asus`, so the URL is `https://asus.<tailnet>.ts.net`. On the phone, on **Wi-Fi** and then on **mobile data** with Wi-Fi off: open the URL in Chrome, wait for the first certificate (a few seconds the first time), see the feed. Then ⋮ → **Install app**. Expect a "Jobs" icon that opens full-screen.

- [x] **D6. Failure screens**
- `sudo systemctl stop job-finder-web` → open the app → expect the **Can't reach the Asus** screen (the 502 path). `sudo systemctl start job-finder-web` → Retry → feed.
- Turn Tailscale off on the phone → open the app → the same screen (the network-error path). Turn it back on.
- `sudo systemctl start job-finder-alert@job-finder-web.service.service` → expect the Discord message (alert wiring for the new unit's name).

- [x] **D7. Reboot test**
```
$ sudo reboot
```
**Don't log in at the console** (the encrypted home must not be needed). From the phone on mobile data, open the app → feed. Then over SSH:
```
$ systemctl is-active tailscaled job-finder-web && tailscale serve status && systemctl list-timers 'job-finder*'
```
Expect `active active`, the same serve mapping (it lives in tailscaled's state, `--bg` makes it persistent), and both timers scheduled.

- [x] **D8. First real morning:** after the next 07:00 run, swipe a few jobs, run `uv run job-finder swipes` on the Asus, and check `ranked` no longer lists them.

- [x] Update `CLAUDE.md` (architecture: `web/`, `rank/feed.py`, `decisions`, `job-finder web`/`swipes`, `ranked --all`; deploy: third unit, `data/` folder) and `docs/plan-deploy-asus.md` (DB path, Tailscale). Commit and push.

---

## Not in this plan (deliberately)

- Card-content redesign: waits for the user's notes from this week of using `ranked`. Then a small follow-up plan changes `_card.html` (and maybe `job_view`).
- Offline reading, preferences screen, Pi-hole as tailnet DNS, automatic weight tuning, application stages beyond `applied_at` (phase 9 moves those rows into `applications`).
- Any route that starts a run or calls the AI.

## Left to the builder

CSS styling (keep it light, readable in sunlight, thumb-reachable buttons), exact swipe thresholds and animation, icon artwork, template structure, how many cards render per page (≈30), the exact wording of empty states.

## Self-review notes

- Every user requirement maps to a slice: Saved + applied (S3), safe migration with backup and window (D3), Tailscale apt repo, `--accept-dns=false`, key expiry, serve persistence across a reboot (D1, D5, D7), web unit hardening, ReadWritePaths, single worker, OnFailure, reboot test (6a, D4, D7), PWA manifest + icons + offline-only SW (6a), tests for auth, feed rules, undo, rescue and report (S1–S5), slice order (Global Constraints).
- Not verified yet, checked during the build: that `tailscale serve` strips a client-supplied `Tailscale-User-Login` header (it should, since it sets it itself. D4's curl shows the app side). That uvicorn doesn't import `subprocess` at module import (affects only the import test's scope). That `uv_build` packages `web/templates` and `web/static` (*verified* in 6a with `uv build`).
