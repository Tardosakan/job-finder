# Phase 9a: accounts — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-27 · Spec: `docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`,
part 1 ("Accounts"). Parts 2–5 get their own plans.

**Goal:** one account = one person. The phone's Tailscale login picks the account; each
account has its own preferences, saved searches, feed, decisions and saved jobs. Collection
stays shared: collected once, ranked per account.

**Architecture:** an account is the existing `profiles` row plus a `login` column
(migration 0008). Everything per person already hangs off `profile_id` (preferences,
decisions, saved searches), so no table moves. The web app looks the request's login up in
`profiles` instead of comparing it with `ALLOWED_TAILSCALE_LOGIN`, which goes away. The
CLI gets an `account` command and a global `--account NAME` (default `default`). `enrich`
stops assuming one person: an ad is skipped as "hidden" only when **every** account's card
rules hide it, and the AI's role-family list is the **union** of all accounts' lists.

*Why `profiles` and not a new `users` table* (the spec leaves it to the builder): one
account has one set of preferences (the author's decision), so a `users → profiles` split
would be a table with one row per row. The column keeps every existing query and test; a
later "several routes per person" can still add `users` above `profiles`.

**Tech Stack:** Python 3, SQLite (numbered migrations), argparse CLI, FastAPI web app,
pytest.

## Global Constraints

- The five checks (`CLAUDE.md`) pass before every commit.
- Schema changes only as a new numbered migration: `db/migrations/0008_accounts.sql`.
  Only the CLI migrates; `web` refuses an old schema.
- Logins are compared **stripped and casefolded** (today's rule in `web/app.py`), and
  stored that way.
- The web app's rules stay: every request needs a known `Tailscale-User-Login`; POSTs
  JSON and not cross-site; GETs `query_only`; no import of `enrich`, `pipeline`,
  `extract.ai`.
- The real tailnet name and real logins never go into the repo; tests use
  `me@example.com`-style logins.
- Collected postings are shared; nothing per account is added to `postings`.
- Not in this plan (spec part 1, *Claude's calls*): the feed applies no per-account place
  rule (cards are already dropped before storing when no account's rule keeps them);
  filters stay in config files; no account deletion or rename; the setting "make CV after
  a like" comes with part 3; the per-account inbox with part 5.

## Review Focus

1. **A login in another case or with spaces** (`" Me@Example.COM "`) reaches the same
   account → test in Task 4.
2. **Account B acts on account A's decision** (undo, mark applied, Saved): B gets 404 and
   A's decision is unchanged → test in Task 4.
3. **Two accounts save the same keyword**: the collector runs it once → test in Task 2.
4. **A second account without a role-family list** must not empty the AI's list, and one
   with a different list must extend it (one re-read, through `prompt_version_for`) →
   test in Task 3.
5. **`account login` with a login another account already has** fails with a clear
   message and changes nothing → test in Task 1.

## Files

- Create: `src/job_finder/db/migrations/0008_accounts.sql`, `src/job_finder/db/accounts.py`,
  `tests/test_accounts.py`
- Modify: `src/job_finder/cli.py`, `src/job_finder/enrich.py`,
  `src/job_finder/rank/prefs.py`, `src/job_finder/web/app.py`,
  `src/job_finder/web/api.py` (if it reads the profile itself), `src/job_finder/config.py`
- Modify tests: `tests/test_db.py` (schema version), `tests/test_cli.py`,
  `tests/test_enrich.py`, `tests/test_prefs.py`, `tests/test_web.py`, `tests/test_api.py`,
  `tests/test_config.py`, `tests/test_pipeline.py`
- Docs: `CLAUDE.md` (web rule line), `docs/architecture.md`, `docs/usage.md`,
  `docs/plan-deploy-asus.md`, `docs/roadmap.md` §8, `docs/history.md`

---

### Task 1: The `login` column and `db/accounts.py`

**Files:**
- Create: `src/job_finder/db/migrations/0008_accounts.sql`, `src/job_finder/db/accounts.py`
- Test: `tests/test_accounts.py`; update the schema-version assertion in `tests/test_db.py`

**Interfaces:**
- Produces (in `db/accounts.py`):
  - `@dataclass(frozen=True) class Account: id: int; name: str; login: str | None`
  - `normalise_login(raw: str) -> str` — `raw.strip().casefold()`; raises `ValueError`
    on an empty result.
  - `list_accounts(conn) -> list[Account]` — ordered by id.
  - `account_by_name(conn, name: str) -> Account | None`
  - `account_for_login(conn, raw_login: str) -> Account | None` — normalises first.
  - `add_account(conn, name: str, *, login: str | None = None) -> Account` — name
    stripped, non-empty; `ValueError` on a taken name or login.
  - `set_login(conn, name: str, raw_login: str) -> Account` — `ValueError` on an
    unknown name or a login another account has. Setting the account's own login again
    is fine.
  - Nobody commits inside these functions; callers commit (as in `db/searches.py`).

- [x] **Step 1: Write the failing tests** in `tests/test_accounts.py`:
  - `test_migration_adds_login_column`: after `open_db`, `PRAGMA table_info(profiles)`
    has `login`; `PRAGMA user_version` is 8.
  - `test_login_is_unique_when_set`: two profiles with `login IS NULL` are fine; a second
    row with the same login raises `sqlite3.IntegrityError`.
  - `test_normalise_login`: `normalise_login(" Me@Example.COM ") == "me@example.com"`;
    `normalise_login("  ")` raises `ValueError`.
  - `test_add_and_find_account`: `add_account(conn, "anna", login="Anna@Example.com")`;
    `account_for_login(conn, "anna@example.com ").name == "anna"`;
    `account_by_name(conn, "anna").login == "anna@example.com"`.
  - `test_unknown_login_finds_nothing`: `account_for_login(conn, "x@example.com") is None`.
  - `test_set_login_on_default`: after `ensure_default_profile(conn)`,
    `set_login(conn, "default", "me@example.com").login == "me@example.com"`.
  - `test_set_login_taken_by_other_account` (Review Focus 5): `anna` has
    `anna@example.com`; `set_login(conn, "default", "ANNA@example.com")` raises
    `ValueError` whose message names `anna`; `default`'s login is unchanged.
  - `test_set_login_unknown_account`: raises `ValueError`.
  - `test_add_account_taken_name`: `add_account(conn, "default")` after
    `ensure_default_profile` raises `ValueError`.

- [x] **Step 2: Run them, expect failures**

  Run: `uv run pytest tests/test_accounts.py -v` — FAIL (no module `job_finder.db.accounts`).

- [x] **Step 3: Write `0008_accounts.sql`**: `ALTER TABLE profiles ADD COLUMN login TEXT;`
  and `CREATE UNIQUE INDEX profiles_login ON profiles (login) WHERE login IS NOT NULL;`
  (SQLite can't add a `UNIQUE` column; the partial index does the same). A header comment
  in the style of the other migrations: "Phase 9a: an account is a profile with the
  Tailscale login that opens it."

- [x] **Step 4: Write `db/accounts.py`** with the interfaces above. Turn the index's
  `IntegrityError` into the `ValueError` with the other account's name (look it up first,
  so the message can name it).

- [x] **Step 5: Run the tests and the schema test**

  Run: `uv run pytest tests/test_accounts.py tests/test_db.py -v` — PASS (update
  `test_db.py`'s expected `user_version` to 8 if it asserts one).

- [x] **Step 6: Five checks, commit**

  `git commit -m "feat(db): accounts: a login column on profiles"`

### Task 2: The CLI: `account` commands and `--account`

**Files:**
- Modify: `src/job_finder/cli.py`
- Test: `tests/test_cli.py`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: Task 1's `list_accounts`, `add_account`, `set_login`, `account_by_name`.
- Produces:
  - `job-finder account list` — one line per account: `#id  name  login` (`—` when none).
  - `job-finder account add NAME [--login LOGIN]`
  - `job-finder account login NAME LOGIN` — sets or replaces the login.
  - A top-level `--account NAME` option (default `default`), parsed before the
    sub-command. `_profile_id(args, conn) -> int`: for `default`, `ensure_default_profile`
    (today's behaviour); for any other name, its id, or a `UsageError`
    `"no account named 'x' (known: [...]); add it with: job-finder account add x"`.
  - Every command that today calls `ensure_default_profile(conn)` for **one person's**
    data uses `_profile_id(args, conn)` instead: `init`, `search add`, `prefs list`,
    `prefs import`, `prefs enable/disable`, `ranked`, `swipes`. `search list` lists all
    accounts' searches with the account's name in a column. `collect`, `enrich`, `runs`,
    `jobs`, `show`, `usage`, `backup` stay account-free.
  - `_default_sources`'s check of `[profiles.<name>]` keeps its logic; its message drops
    "more profiles come in phase 9a" and says
    `"... (known: [...]); add it with: job-finder account add <name>"`.
  - `prefs enable/disable ID` must refuse an id of another account's preference
    (`UsageError` "no preference #ID in account 'x'").

- [x] **Step 1: Write the failing tests** in `tests/test_cli.py` (use the existing
  `main([...])` test style):
  - `test_account_add_list_login`: `account add anna --login Anna@Example.com` → 0;
    `account list` prints a line with `anna` and `anna@example.com` and a line with
    `default`; `account login default me@example.com` → 0 and `list` shows it.
  - `test_account_login_taken_is_a_usage_error`: exit code 2 (the CLI's usage-error code;
    check `UsageError` handling in `main`), message names `anna`.
  - `test_prefs_import_into_other_account`: `--account anna prefs import FILE` → anna's
    preferences set, `default`'s unchanged.
  - `test_search_add_into_other_account_and_list`: `--account anna search add "orvos"`;
    `search list` shows `orvos` with `anna`.
  - `test_unknown_account_is_a_usage_error`: `--account nobody ranked` → usage error
    naming `nobody`.
  - `test_prefs_enable_other_accounts_id_refused`.
  - `test_sources_toml_unknown_profile_message`: the `[profiles.x]` error text contains
    `job-finder account add x`.
- [x] **Step 1b:** in `tests/test_pipeline.py`, `test_same_keyword_in_two_accounts_runs_once`
  (Review Focus 3): two profiles each with enabled search `("profession", "helpdesk")`
  and different `max_pages` (1, 3); `planned_searches(conn) == [("profession",
  "helpdesk", 3)]` and a `run_collect` with a fake source sees the keyword once.
  (`planned_searches` already groups; this pins it.)

- [x] **Step 2: Run them, expect failures** — `uv run pytest tests/test_cli.py tests/test_pipeline.py -v`.

- [x] **Step 3: Implement** in `cli.py` as in Interfaces. `account` follows the
  `search`/`prefs` sub-parser pattern; the handlers commit.

- [x] **Step 4: Run** `uv run pytest -v` — PASS (existing CLI tests keep working, since
  `--account` defaults to `default`).

- [x] **Step 5: Five checks, commit** — `git commit -m "feat(cli): account commands and --account"`

### Task 3: `enrich` for several accounts

**Files:**
- Modify: `src/job_finder/rank/prefs.py`, `src/job_finder/enrich.py`, `src/job_finder/cli.py`
  (`_run_enrich`, `_enrich`'s `--refetch-ads` and `--retry-failed`),
  `src/job_finder/db/preferences.py`
- Test: `tests/test_prefs.py`, `tests/test_enrich.py`

**Interfaces:**
- Produces:
  - In `rank/prefs.py`:
    `union_role_families(pref_sets: Sequence[Sequence[Preference]]) -> tuple[str, ...]`
    — every family from each set's `role_families(...)`, each once, sorted. An empty set
    or a set without the rule adds nothing.
  - In `rank/ranker.py` (beside `card_hidden`), **your function**:
    ```python
    def hidden_for_everyone(
        view: JobView, pref_sets: Sequence[Sequence[Preference]]
    ) -> bool:
        """True when every account's card rules hide this job, so nobody would see it
        and its ad is not worth fetching or reading. With no accounts (an empty
        pref_sets), nothing is hidden: a job nobody has judged yet is still read."""
    ```
    `card_hidden(job, prefs)` returns a `Reason` or `None`; this one returns a `bool`.
  - In `db/preferences.py`: `enabled_preference_sets(conn) -> list[list[Preference]]` —
    one list per account (ordered by account id) of its enabled preferences.
  - `run_enrich(..., prefs=...)` and the three helpers in `enrich.py` that call
    `card_hidden(job_view(posting, None, None), prefs)` take
    `pref_sets: Sequence[Sequence[Preference]] = ()` instead and call
    `hidden_for_everyone(...)`.
  - `cli._run_enrich`: `pref_sets = enabled_preference_sets(conn)`; the extractor gets
    `families=union_role_families(pref_sets)`. `--retry-failed` uses
    `prompt_version_for(union_role_families(pref_sets))`; `--refetch-ads` keeps texts of
    jobs `hidden_for_everyone`.

- [x] **Step 1: Write the failing tests**
  - `tests/test_prefs.py::test_union_role_families`: sets with `("it support", "soc")`,
    `()`, and `("nursing", "it support")` → `("it support", "nursing", "soc")`; an empty
    list of sets → `()`.
  - `tests/test_prefs.py::test_union_unchanged_by_account_without_families` (Review
    Focus 4): adding an empty set doesn't change the union, so `prompt_version_for` gives
    the same version string; adding `("nursing",)` changes it.
  - `tests/test_ranker.py` (or wherever `card_hidden` is tested)
    `test_hidden_for_everyone`: a card hidden by set A but not by set B → `False`;
    hidden by both → `True`; `pref_sets=[]` → `False`; one set that hides it → `True`.
  - `tests/test_enrich.py::test_ad_wanted_by_one_account_is_read`: two accounts, one
    whose card rule hides the posting; `run_enrich(..., pref_sets=[hiding, plain])`
    reads (extracts) it; with `pref_sets=[hiding]` it is skipped as today.
  - Existing `test_enrich*.py` calls with `prefs=[...]` become `pref_sets=[[...]]`.

- [x] **Step 2: Run them, expect failures** —
  `uv run pytest tests/test_prefs.py tests/test_ranker.py tests/test_enrich.py -v`.

- [x] **Step 3: Implement** `union_role_families`, `enabled_preference_sets`, the
  `pref_sets` parameter and the CLI wiring. Leave `hidden_for_everyone`'s body as
  `raise NotImplementedError` with the docstring and tests in place, and hand it to the
  author (see `CLAUDE.md`, "your function"). Continue once their body passes.

- [x] **Step 4: Run** `uv run pytest -v` — PASS.

- [x] **Step 5: Five checks, commit** — `git commit -m "feat(enrich): read ads any account wants; role families from all accounts"`

### Task 4: The web app and API pick the account by login

**Files:**
- Modify: `src/job_finder/web/app.py`, `src/job_finder/web/api.py` (if it reads the
  profile), `src/job_finder/config.py`, `src/job_finder/cli.py` (`_web`)
- Test: `tests/test_web.py`, `tests/test_api.py`, `tests/test_config.py`

**Interfaces:**
- Consumes: Task 1's `account_for_login`, `list_accounts`.
- Produces:
  - `Settings.allowed_tailscale_login` and `ALLOWED_TAILSCALE_LOGIN` are removed.
    `create_app(settings)` no longer raises for it.
  - The middleware reads the header, looks it up with `account_for_login` on a
    `query_only` connection (via `starlette.concurrency.run_in_threadpool`, since sqlite3
    blocks), and either answers 403 `error.not_allowed` (missing or unknown login) or
    sets `request.state.account_id: int` and continues. CSRF checks unchanged, after the
    login check as now.
  - `profile_of(conn)` and `feed_now(conn)` become `profile_of(request)` and
    `feed_now(conn, account_id: int)`: every route takes the account from
    `request.state.account_id`, never `default_profile_id`. Decision, undo, applied and
    Saved routes look decisions up **within that account** (the existing functions take
    `profile_id`; pass the account's).
  - `job-finder web` refuses to start when no account has a login:
    `"no account has a login: run job-finder account login default <your Tailscale login>"`
    (replaces today's "ALLOWED_TAILSCALE_LOGIN is not set" message, `cli.py:709`).

- [x] **Step 1: Change the test setup first.** `tests/test_web.py`'s `web_settings` drops
  `login=`; the `db_path`/`client` fixtures run `set_login(conn, "default", LOGIN)` and
  commit. Same in `tests/test_api.py`. Remove the `ALLOWED_TAILSCALE_LOGIN` cases from
  `tests/test_config.py` and the two `test_web.py` tests that expect that message
  (lines ~122 and ~140); replace the second with `test_web_refuses_without_any_login`
  (the new message).

- [x] **Step 2: Write the failing tests** (in `tests/test_web.py` unless noted):
  - `test_login_case_and_spaces` (Review Focus 1): `" ME@example.COM "` gets 200 on `/`.
  - `test_unknown_login_403` and `test_missing_login_403` (keep the existing ones if
    they already cover this; with a DB lookup they must still pass).
  - `test_second_account_sees_its_own_feed`: account `anna` (login `anna@example.com`)
    with its own preferences; A likes posting P; `anna`'s feed still lists P, A's
    doesn't.
  - `test_other_account_cannot_undo_or_mark_applied` (Review Focus 2): A likes P; as
    `anna`, POST undo for P → 404, POST applied for P → 404; A's decision still there,
    `applied_at` still NULL.
  - `test_saved_is_per_account`: A's Saved lists P, `anna`'s Saved is empty.
  - `tests/test_api.py::test_api_feed_per_account`: `GET /api/feed` as `anna` uses
    `anna`'s preferences (a preference only `anna` has changes the score).

- [x] **Step 3: Run them, expect failures** — `uv run pytest tests/test_web.py tests/test_api.py tests/test_config.py -v`.

- [x] **Step 4: Implement** as in Interfaces. The import-ban test (web never imports
  `enrich`, `pipeline`, `extract.ai`) must still pass; `db/accounts.py` imports nothing
  from those.

- [x] **Step 5: Run** `uv run pytest -v` — PASS.

- [x] **Step 6: Five checks, commit** — `git commit -m "feat(web): the Tailscale login picks the account"`

### Task 5: Docs and the deploy on the Asus

**Files:** `CLAUDE.md`, `docs/architecture.md`, `docs/usage.md`,
`docs/plan-deploy-asus.md`, `docs/roadmap.md`, `docs/history.md`

- [x] **Step 1: Update the docs.**
  - `CLAUDE.md` Rules, the web line: "every request needs a `Tailscale-User-Login` that
    belongs to an account (`job-finder account login`)".
  - `docs/architecture.md`: `db/accounts.py`; `--account`; the web middleware's lookup;
    `enrich`'s `pref_sets` and the union of role families; schema 8.
  - `docs/usage.md`: the `account` commands and `--account`.
  - `docs/plan-deploy-asus.md`: `.env` no longer has `ALLOWED_TAILSCALE_LOGIN`; how to
    add a person (their Tailscale login, `account add`, `--account x prefs import`).
  - `docs/roadmap.md` §8: priority 6 (Profiles, 9a) done as accounts; link the spec.
  - Mark this plan's steps done and add a Log section with findings.
- [x] **Step 2: Five checks, commit** — `git commit -m "docs: accounts (9a)"`, then push
  (with the author's go).
- [x] **Step 3: Deploy, the author on the Asus**, one step at a time:
  1. `cd /srv/job-finder && git pull` (as the deploy user, as in `plan-deploy-asus.md`).
  2. `uv run job-finder account login default <your Tailscale login>` — migrates to
     schema 8 and opens your account for your login.
  3. Remove the `ALLOWED_TAILSCALE_LOGIN` line from `.env`.
  4. `sudo systemctl restart job-finder-web` — then open the app on the phone: the feed
     must look the same as before.
  5. Record the deploy and the rollback target (the commit before Task 1) in
     `docs/history.md`. Rolling back past migration 0008 needs the backup from before
     step 2 (the 06:30 backup of that day).

## Log

- Tasks 1–4 built test-first on `feat/9a-accounts`; 1041 tests pass.
- Task 3: `hidden_for_everyone()` was planned as the author's function; the author asked
  Claude to write it.
- Task 4: undo of another account's decision answers 409 (as for "not your latest"), not
  404: `undo_last()` can't tell the two apart, and nothing changes either way. Marking it
  applied answers 404.
- Task 4: a fresh database with no login answers 403 to everything, so the old "no
  profile yet" paths can no longer be reached from the phone; they stay as harmless
  branches. The offline page now needs the account table (the login check reads it).
- Deployed 2026-10-27 (`docs/history.md`): the Asus ran `b273413` before; the migration
  ran on `account login default …`; the phone works as before.
- Final review (fresh reviewer): fixed another account's role family neutralising
  `role_family_other`, and `search remove` crossing accounts. Deferred: an account
  without enabled preferences makes enrich read every ad; a DB error in the login lookup
  is a bare 500; `web` doesn't mention a leftover `ALLOWED_TAILSCALE_LOGIN`.
