# Phase 9e: the "you applied" email — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-29 · **Spec:** part 5 of
`docs/superpowers/specs/2026-10-27-accounts-and-cv-design.md`, changed by this plan's
"What we agreed" (approved in chat on 2026-10-29).

**Goal:** when profession.hu's "Jelentkezés sikeresen elküldve" email reaches the alerts
inbox, the daily collect marks the matching liked job applied, exactly as "Mark applied"
does (the CV clean-up included).

**Architecture:** a new parser module (`sources/profession_applied.py`, an `APPLY_PARSER`
found like `ALERT_PARSER`s) reads the title and company. The email adapter turns each
confirmation into an `Application` on its `SearchOutcome`. The pipeline hands them to
`applied.py`, which finds the profile by the email's `To` address (new `email` key in
`sources.toml`'s `[profiles.<name>]`) and the one liked job with that title and company,
then calls the existing `mark_applied()` and `send()`. No schema change.

**Tech Stack:** Python 3.12, SQLite, BeautifulSoup (already there), pytest. No new
dependency, no Android or web change.

## What we agreed

- **Forward, not log in:** a Gmail filter in the personal inbox forwards only these
  emails to the alerts inbox. The server never gets the personal Gmail's password.
- **The email has no link or id of the job** (all its links are "similar jobs"), so the
  spec's "by the ad id or link" is replaced by **title + company**. Title: the subject,
  `Jelentkezés sikeresen elküldve <title> állásra`. Company: the body's row under the
  title, `<company> | <place>`.
- **Whose:** the email's `To` address (DKIM-signed: `h=From:To:Subject:Date`) →
  the profile whose `email` it is.
- **Only jobs liked in the app**, not yet applied. Exactly one match → applied, with the
  email's `Date` as the applied time. No match, two matches, an unknown `To` → nothing
  (a log line). Jobs applied to outside the app: out of scope for now.
- **Clean-up:** the existing `send()` (`db/tailored.py`): the PDF is dropped, the CV text
  is kept as sent. The same for the email and for a tap on "Mark applied".
- Not in this plan: a phone notification and notification settings (next part, a
  roadmap §8 item), the cover letter (later), keeping the email's attached PDF.
- My calls: an `email` key per profile in `sources.toml` (not the Tailscale login, which
  only happens to be the same address today); a recognised confirmation is moved to the
  done label whether it matched or not (moving it back re-reads it); title and company
  compare ignoring case and spacing, but not accents.

## Global Constraints

- The five checks (`CLAUDE.md`) pass before every commit.
- No schema change: `mark_applied()` and `send()` exist; `decisions.applied_at` exists.
- Real emails never go into the repo: the real one stays in the git-ignored
  `local/applied/`; the fixture is invented (as `tests/fixtures/alerts/README.md` says).
- The web app is untouched; nothing new imports adapter modules but the registry.
- After `send()` drops a PDF, `checkpoint_wal()` runs after the commit (`db/tailored.py`).
- Sender `noreply@profession.hu`, DKIM domain `profession.hu`, subject prefix
  `Jelentkezés sikeresen elküldve `, suffix ` állásra`.

## Review Focus

- Another email from `noreply@profession.hu` (not a confirmation) → skipped quietly, left
  in the inbox, no warning (Task 2).
- A run whose only outcome is a confirmation (no cards) is not "0 jobs parsed — layout
  changed" (Task 2).
- The same email read twice (moved back to the inbox) → the first applied date stays,
  nothing else changes (Task 3).
- A liked job with the same title and company in another profile, or a repost liked twice
  → no wrong job is marked (Task 3).
- Spacing or a non-breaking space in the HTML title → still matches (Task 3, `same_name`).

## Files

- Create: `src/job_finder/sources/profession_applied.py`, `src/job_finder/applied.py`,
  `tests/fixtures/alerts/applied.eml`, `tests/test_profession_applied.py`,
  `tests/test_applied.py`
- Modify: `sources/base.py`, `sources/registry.py`, `sources/email_alerts.py`,
  `pipeline.py`, `health.py`, `cli.py`, `db/decisions.py`, `sources.example.toml`,
  `tests/fixtures/alerts/README.md`, `tests/test_email_alerts.py`, `tests/test_health.py`,
  `tests/test_profiles_config.py`, `tests/test_pipeline.py`

### Task 1: Read the confirmation email

**Files:** `sources/base.py`, `sources/registry.py`, `sources/profession_applied.py`,
the fixture + its README, `tests/test_profession_applied.py`

**Interfaces:**
- Produces (`sources/base.py`):
  `ApplyParser(senders: frozenset[str], dkim_domain: str, parse: Callable[[str, str], tuple[str, str] | None])`
  — frozen dataclass like `AlertParser`; `parse(subject, html)` returns
  `(title, company)`, `None` when the email is not a confirmation, and raises
  `ValueError` when it is one but the company row is missing.
  `Application(to: str, title: str, company: str, sent_at: datetime)` — frozen, slots;
  `to` lower case.
- Produces (`sources/registry.py`): `apply_parsers(package="job_finder.sources") -> list[ApplyParser]`
  (every module's `APPLY_PARSER`; share the loop with `alert_parsers()`).
- Produces (`sources/profession_applied.py`): `parse_confirmation(subject: str, html: str) -> tuple[str, str] | None`,
  `APPLY_PARSER`.

- [ ] **Step 1: The fixture.** Cut `local/applied/*.eml` down to `applied.eml` the way
  the README describes: the real markup around "Sikeres jelentkezés!", the title row and
  the company row; title `Teszt ügyfélszolgálati munkatárs`, company
  `Példa Informatika Zrt.`, place `Budapest`; `To: Teszt Elek <teszt@example.com>`;
  the "Hasonló állások" block, the salary, the CV file name, tokens and the PDF
  attachment removed; a hand-written `Authentication-Results: mx.google.com; dkim=pass header.i=@profession.hu`.
  Add a line for it to the README. `tests/test_alert_fixtures.py` must still pass.
- [ ] **Step 2: Failing tests** in `tests/test_profession_applied.py`:
  - `test_reads_title_and_company`: the fixture's subject + HTML →
    `("Teszt ügyfélszolgálati munkatárs", "Példa Informatika Zrt.")`
  - `test_other_subject_is_not_mine`: subject `"Elfelejtett jelszó"` → `None`
  - `test_company_row_missing_raises`: the right subject, `html="<p>x</p>"` → `ValueError`
  - `test_registered`: `APPLY_PARSER in apply_parsers()`,
    `APPLY_PARSER.senders == {"noreply@profession.hu"}`, `alert_parsers()` unchanged.
- [ ] **Step 3: Run** `uv run pytest tests/test_profession_applied.py`. Expected: FAIL (no module).
- [ ] **Step 4: Implement.** Title from the subject (prefix and suffix stripped, spaces
  collapsed). Company: the `<td>` whose own text is the title, then the first `<td>` of
  the next row, its text up to ` | `.
- [ ] **Step 5: Run** the Step 3 command and `tests/test_alert_fixtures.py`. Expected: PASS.
- [ ] **Step 6: Commit** — `feat(sources): read profession.hu's application confirmation`.

### Task 2: The email adapter yields applications

**Files:** `sources/base.py`, `sources/email_alerts.py`, `health.py`,
`tests/test_email_alerts.py`, `tests/test_health.py`

**Interfaces:**
- Consumes: Task 1's `ApplyParser`, `Application`, `apply_parsers()`.
- Produces: `SearchOutcome.applications: tuple[Application, ...] = ()` (last field).
  `EmailAlerts(..., apply: Sequence[ApplyParser] = ())`; `_build` passes `apply_parsers()`.

- [ ] **Step 1: Failing tests** (the fixture through `FakeMailbox`):
  - `test_confirmation_becomes_an_application_and_is_moved`: one outcome,
    `cards == []`, `applications == (Application("teszt@example.com", "Teszt ügyfélszolgálati munkatárs", "Példa Informatika Zrt.", <the Date header>),)`,
    the email in `job-finder/done` after the next pull.
  - `test_other_noreply_email_is_skipped_quietly`: same sender, other subject → no
    outcome, stays in the inbox, no inbox warning.
  - `test_confirmation_failing_dkim_stays_with_a_warning`: as the alert case.
  - In `tests/test_health.py`, `test_applications_count_as_a_result`: one email outcome
    with no cards and one application → no "0 jobs parsed" problem.
- [ ] **Step 2: Run** `uv run pytest tests/test_email_alerts.py tests/test_health.py`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `_read`, a sender found in the apply parsers goes the
  same DKIM way. `parse(...) is None` is logged and skipped like a non-alert sender.
  Otherwise the outcome holds the one `Application` (keyword as in `_outcome`). Move
  when `outcome.cards or outcome.applications`. In `health.evaluate`, `pages` counts an
  outcome with applications as not empty.
- [ ] **Step 4: Run** the Step 2 command, then all of `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(sources): the email adapter passes on application confirmations`.

### Task 3: Mark the liked job applied

**Files:** `applied.py`, `db/decisions.py`, `sources/registry.py`, `pipeline.py`,
`cli.py`, `sources.example.toml`, `tests/test_applied.py`, `tests/test_pipeline.py`,
`tests/test_profiles_config.py`

**Interfaces:**
- Consumes: `Application`; `mark_applied()`, `send()`, `checkpoint_wal()`,
  `account_by_name()`.
- Produces:
  - `ProfileConfig.email: str | None = None` (lower case; must contain `@`; two
    profiles with the same address → `SourceConfigError`).
  - `db/decisions.py`: `all_likes(conn, profile_id: int) -> list[tuple[int, str, str | None, bool]]`
    — `(decision id, title, company, applied)` of every like (was `open_likes`, see Log).
  - `applied.py`: `same_name(a: str, b: str | None) -> bool` (**your function**);
    `record_applications(conn, applications: Sequence[Application], owners: Mapping[str, str]) -> int`
    (owners: address → profile name; the number marked; does not commit).
  - `run_collect(..., owners: Mapping[str, str] = {})`; `RunReport.applied: int`.

- [ ] **Step 1: Failing tests** in `tests/test_applied.py`:
  - `same_name`: equal → True; `"it ügyfélszolgálati MUNKATÁRS"` vs
    `"IT Ügyfélszolgálati munkatárs"` → True; `"IT  Ügyfélszolgálati munkatárs "` vs
    the same with single spaces → True; `"IT munkatárs"` → False; `b=None` → False;
    `"Ugyfelszolgalati"` vs `"Ügyfélszolgálati"` → False.
  - `test_marks_the_one_liked_match`: liked posting with that title/company and an
    approved tailored CV → returns 1; `applied_at == sent_at.isoformat(timespec="seconds")`;
    the tailored CV is `sent` with `pdf IS NULL` and its text kept.
  - `test_read_twice_keeps_the_first_date`: second call with a later `sent_at` → 0, date unchanged.
  - `test_two_matches_mark_nothing`, `test_not_liked_marks_nothing` (a `pass`),
    `test_unknown_address_marks_nothing`,
    `test_other_profiles_like_is_not_touched` (profile 2 liked it; the email is profile 1's).
  - `tests/test_profiles_config.py`: `email = "Teszt@Example.com"` → `"teszt@example.com"`; `email = "x"`
    and a duplicate address → `SourceConfigError`.
  - `tests/test_pipeline.py`, `test_collect_marks_applied`: a fake collector yields one
    outcome with an application; `run_collect(..., owners={...})` → `report.applied == 1`.
- [ ] **Step 2: Run** `uv run pytest tests/test_applied.py tests/test_pipeline.py`. Expected: FAIL.
- [ ] **Step 3: Write `applied.py`** with `same_name`'s docstring and
  `raise NotImplementedError  # your function` as its body. The docstring: True when both
  are the same after lower-casing and collapsing every run of whitespace (a
  non-breaking space too) to one space and trimming; `b is None` → False.
  Then `record_applications`, `all_likes`, the `email` key, and in `run_collect`: after
  `upsert_cards`, `record_applications(...)` before the per-outcome commit; when it
  marked any, `checkpoint_wal(conn)` after that commit. `cli.py`: `_default_sources`
  also returns `owners` from `config.profiles` (`{}` when sources are passed in);
  print `marked N job(s) applied` when `report.applied`. `sources.example.toml`: a
  commented `# email = "you@example.com"` line under `[profiles.default]`, saying it is
  the address profession.hu writes to.
- [ ] **Step 4: The author writes `same_name()`.** Run the Step 2 command. Expected: PASS.
- [ ] **Step 5: Commit** — `feat: the confirmation email marks the liked job applied`.

### Task 4: Forward, try it, docs, deploy

**Files:** the spec's part 5, `docs/roadmap.md` §8, `docs/architecture.md`,
`docs/usage.md`, `CLAUDE.md` ("Where we are"), `docs/history.md`, this plan's Log.

- [ ] **Step 1: Docs.** Spec part 5: "by the ad id or link" → title + company, with a
  pointer here. Roadmap §8: a new item "Notifications and their settings" (the phone
  hears about an email-marked application, and more), next after this one.
  Architecture: the two new modules. Usage: the Gmail filter and the `email` key.
  Commit and push — `docs: the "you applied" email (9e)`.
- [ ] **Step 2: Deploy** (the author, on the Asus, one step at a time, following
  `docs/plan-deploy-asus.md`): backup → `git pull` → `uv sync --frozen` → add
  `email = "<personal address>"` under `[profiles.default]` in `sources.toml`. No
  migration, no restart (the timer's next collect runs the new code). Rollback target:
  `5065f7b`.
- [ ] **Step 3: The Gmail filter** (the author, personal Gmail in the browser):
  Settings → Forwarding and POP/IMAP → add the alerts address (Gmail emails it a
  code, which the alerts inbox receives) → a filter `from:noreply@profession.hu
  subject:"Jelentkezés sikeresen elküldve"` → Forward to the alerts address.
- [ ] **Step 4: Try it** on the next real application through the app: the job shows
  "Applied" in Saved after the next collect (or it was already tapped, and the date
  stays). Write the result in the Log; record the deploy in `docs/history.md`.

## Log
- **Task 1:** the fixture privacy test (`tests/test_alert_fixtures.py`) now allows a named
  `To` and an email without ads or greeting; the two alerts keep those checks in their
  own test.
- **Task 3:** `same_name()` was written by Claude at the author's request (so it is not
  in `CLAUDE.md`'s list). The pipeline test is in `tests/test_alert_pipeline.py` (it has
  the inbox fakes).
- **Final review** (fresh reviewer, `5065f7b..7f67505`): 0 Critical, 2 Important, both
  fixed test-first: (1) a run with an alert and a confirmation was "warning" ("page
  loaded but no job cards found") and sent a Discord alert; (2) with a repost liked twice
  and one marked applied by hand, the email marked the other: it now matches against
  every like (`all_likes`) and marks only when the one match is not applied yet.
  Deferred minors:
  - an unmatched confirmation (unknown `To`, no or two matches) is only a log line; the
    collect summary could say "N confirmation(s) not matched"
  - two confirmations for the same title in the same minute share a run keyword
  - a non-confirmation `noreply@profession.hu` email that fails DKIM is warned about
  - `applied_at` from an email keeps the email's UTC offset; "Mark applied" uses the
    server's
- **Deployed** 2026-10-29 on the Asus (`6e06a16`; rollback target `5065f7b`, no schema
  change): backup, `git pull`, `uv sync --frozen`, `email` under `[profiles.default]`.
  Gmail: a second filter forwards `noreply@profession.hu` + "Jelentkezés sikeresen
  elküldve" to the alerts inbox (the forwarding address was already set up for the
  alerts). Still to see: the first real confirmation marking a job applied.
