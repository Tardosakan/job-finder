# Android step 17: the "marked applied" notification — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** when a "you applied" email (phase 9e) marks a liked job applied, the phone shows
"Marked applied" / "<title> at <company>"; a tap opens Saved. Second part of roadmap §8
item 10, after the morning notification (`docs/plan-android-step-16.md`).

**Architecture:** the server remembers **who** marked a job applied (migration 0014:
`decisions.applied_by`, `'email'` or `'hand'`) and `/api/saved` sends it with the company.
The app's `CvWatcher` already reads `/api/saved` every 15 minutes; it also hands that list
to one pure function, `appliedNews()`, which finds email-marked jobs it has not seen yet.
The seen ids and an on/off switch live in the app's DataStore.

**Tech Stack:** Python 3.12, SQLite, FastAPI (server); Kotlin, Jetpack Compose, WorkManager +
Hilt, DataStore, Retrofit (app `job-finder-android`).

**Spec:** this plan's "What we agreed"; the morning one's design
(`docs/superpowers/specs/2026-11-12-morning-notification-design.md`) for the shared parts
(channel per kind, permission check, a Me switch).

## What we agreed (the author, in chat, 2026-11-12)

- **The server remembers who marked it** (a migration), not the app guessing from its own
  taps: reliable for marks made in the web app too.
- **One notification per job:** title "Marked applied", text "<title> at <company>"
  (just "<title>" when the company is unknown). Tap → Saved.
- **Its own switch on Me**, "Applied notification", default on, under Notifications
  beside the morning one; plus its own Android channel, "Applied jobs".
- My calls: the old applied rows get `applied_by = NULL` (unknown; some were by email,
  some by hand, the DB can't tell), and NULL is never announced. The watcher's first look
  only remembers, like `cvNews()`, so installing the app sends no old news. No new watcher:
  `CvWatcher` already fetches `/api/saved`.

## Global Constraints

- Server: the five checks; migration `0014_applied_by.sql`, `LATEST_VERSION == 14`;
  `web` imports nothing new; the API change is additive (`applied_by`, `company` are new
  fields).
- `applied_by` is set only together with `applied_at` (the existing `applied_at IS NULL`
  guard): a second mark, by email or by hand, changes neither.
- App: `appliedBy` and `company` have defaults, so the app still parses an older server
  (and then never announces). App checks: `gradlew.bat spotlessCheck lintDebug
  testDebugUnitTest assembleDebug`.
- With the switch off, the watcher still remembers what it saw: switching on later brings
  no flood.
- No permission → no notification, no crash (`allowed()` in `Notifier.kt`).

## Review Focus

1. **Old marks** (applied before the migration, `applied_by` NULL): never announced.
   Test: a row with `applied = null` stage applied, not seen → no news (Task 4).
2. **Hand marks** (app or web "Mark applied") → no notification. Tests: the web endpoint
   stores `'hand'` (Task 1); a `"hand"` job → no news (Task 4).
3. **The same email read twice** (moved back to the inbox), or a hand tap after the email:
   `applied_by` stays `'email'`, the date stays. Test (Task 1).
4. **Switch off, then on:** no flood. Test: `on = false` → no news but the ids are in the
   new seen set; then `on = true` with that set → no news (Task 4).
5. **Older server** (no `applied_by`): parses, `appliedBy == null`, no news (Tasks 3, 4).

---

### Task 1: the server remembers who marked it

Repo `job-finder`. **Files:** create `src/job_finder/db/migrations/0014_applied_by.sql`;
modify `db/decisions.py` (`mark_applied`, `saved_jobs`), `applied.py`, `web/app.py`
(the one handler behind `/decisions/{id}/applied` and `/api/decisions/{id}/applied`); tests
`tests/test_db.py`, `tests/test_applied.py`, `tests/test_web.py`.

**Produces:**
- Column `decisions.applied_by TEXT CHECK (applied_by IN ('email', 'hand'))`, NULL for
  every existing row.
- `mark_applied(conn, profile_id, decision_id, *, at: datetime, by: Literal["email",
  "hand"]) -> str | None`: sets `applied_by` in the same `UPDATE` as `applied_at`.
  `by` is required (no default), so pyright finds every caller.
- `saved_jobs()` also selects `d.applied_by`.

- [ ] **Step 1: Tests:**
  - `test_db.py`: the pin becomes `LATEST_VERSION == 14`;
    `test_migration_14_adds_applied_by_null_for_old_marks`: a schema-13 DB with one applied
    decision, migrated → its `applied_by` is NULL; inserting `'post'` raises
    `sqlite3.IntegrityError`.
  - `test_applied.py`: after `record_applications`, the row's `applied_by == "email"`;
    `test_second_mark_keeps_who_and_when`: marked by email, then `mark_applied(...,
    by="hand")` a day later → `applied_by` still `"email"`, `applied_at` the first date.
  - `test_web.py`: `test_mark_applied_sets_date` also checks `applied_by == "hand"`.
- [ ] **Step 2: Run** `uv run pytest tests/test_db.py tests/test_applied.py tests/test_web.py`:
  FAIL (no column, no `by`).
- [ ] **Step 3: Implement** the migration (one `ALTER TABLE ... ADD COLUMN`, with a comment
  on why old rows stay NULL), `by` in `mark_applied`, `by="email"` in `applied.py`,
  `by="hand"` in `web/app.py`. Fix the other callers pyright names (tests).
- [ ] **Step 4: Run** the five checks. **Commit:** `feat: remember who marked a job
  applied (migration 14)`.

### Task 2: `/api/saved` sends who and the company

Repo `job-finder`. **Files:** `src/job_finder/web/api.py` (`SavedRowOut`, `saved_out`);
test `tests/test_api.py`.

**Consumes:** `saved_jobs()` rows with `applied_by` and `company` (Task 1).

**Produces:** `SavedRowOut.company: str | None` and
`SavedRowOut.applied_by: Literal["email", "hand"] | None`, after `applied` in the JSON.

- [ ] **Step 1: Test** `test_api_saved_sends_who_applied`: one job marked by email, one by
  hand, one not applied → `applied_by` `"email"`, `"hand"`, `None`; `company` is the
  posting's (`None` for a posting without one).
- [ ] **Step 2: Run** `uv run pytest tests/test_api.py -k saved`: FAIL.
- [ ] **Step 3: Implement.** The HTML Saved page ignores both.
- [ ] **Step 4: Run** the five checks. **Commit:** `feat: /api/saved sends who marked a
  job applied`.

### Task 3: the app reads them

Repo `job-finder-android`. **Files:** `data/network/SavedDto.kt` (`SavedRowDto`),
`model/SavedJob.kt`, `data/FeedRepository.kt` (the saved mapping); test
`data/FeedRepositoryTest.kt`.

**Produces:** `SavedJob.company: String? = null` and `SavedJob.appliedBy: String? = null`
(`"email"`, `"hand"` or `null`), last parameters so existing callers stay.

- [ ] **Step 1: Tests:** `savedReadsWhoApplied` (`"applied_by": "email"`, `"company":
  "Minta Kft."` → `appliedBy == "email"`, `company == "Minta Kft."`);
  `savedFromAnOlderServer` (neither key → both `null`).
- [ ] **Step 2: Implement:** `@SerialName("applied_by") val appliedBy: String? = null`,
  `val company: String? = null` in `SavedRowDto`, passed through.
- [ ] **Step 3: Run** the app checks. **Commit:** `feat: the app reads who marked a job
  applied`.

### Task 4: the rule — **your function** `appliedNews()`

Repo `job-finder-android`. **Files:** create `work/AppliedNews.kt`; test
`work/AppliedNewsTest.kt`.

**Produces:**

```kotlin
/**
 * The email-marked jobs to announce now, and the ids to remember for the next look.
 *
 * - [seen]: the decision ids remembered last time; `null` before the first look.
 * - The ids to remember: every job in [saved] whose `appliedBy` is "email" (seen or not,
 *   announced or not), so a job stays quiet once it was seen.
 * - The news: those jobs whose id is not in [seen]; none when [seen] is `null` (the first
 *   look only remembers) or when [on] is false.
 */
fun appliedNews(
    on: Boolean,
    seen: Set<Long>?,
    saved: List<SavedJob>
): Pair<List<SavedJob>, Set<Long>>
```

Claude writes the file with the KDoc, the signature, `TODO("your function")` as the body,
and the tests; the author writes the body (CLAUDE.md, "How I like to work").

- [ ] **Step 1: Tests** (`AppliedNewsTest`), with a helper
  `job(id, appliedBy = "email")`:
  - `aNewEmailMarkIsNews`: seen `{}`, saved `[job(1)]` → news `[job 1]`, remember `{1}`
  - `alreadySeenIsQuiet`: seen `{1}` → no news, remember `{1}`
  - `firstLookOnlyRemembers`: seen `null`, `[job(1)]` → no news, remember `{1}`
  - `handMarkIsQuiet` (`"hand"`), `oldMarkIsQuiet` (`null`) → no news, remember `{}`
  - `switchedOffRemembers`: `on = false`, seen `{}`, `[job(1)]` → no news, remember `{1}`;
    then `on = true` with `{1}` → no news
  - `twoAtOnce`: seen `{1}`, `[job(3), job(2), job(1)]` → news jobs 3 and 2, remember
    `{1, 2, 3}`
  - `aForgottenJobLeavesTheSet`: seen `{1, 2}`, `[job(2)]` → remember `{2}`
- [ ] **Step 2: Run** `gradlew.bat testDebugUnitTest --tests "*AppliedNewsTest"`: FAIL
  (`TODO`). Hand over to the author with a beginner's walk-through of the pieces they need
  (`filter`, `map`, `toSet()`, `in`, `Pair` / `to`, an `if` that returns early).
- [ ] **Step 3: The author writes the body.** Run the tests: PASS.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: which applied marks to announce
  (appliedNews, written by the author)`.

### Task 5: the switch on Me and the remembered ids

Repo `job-finder-android`. **Files:** `model/Settings.kt`, `data/SettingsRepository.kt`,
`ui/SettingsViewModel.kt`, `ui/me/MeScreen.kt`, `ui/me/MeRoute.kt`, `data/CvSeenStore.kt`,
`res/values/strings.xml`; tests `SettingsRepositoryTest.kt`, `SettingsViewModelTest.kt`,
`ui/me/MeScreenTest.kt`, `data/CvSeenStoreTest.kt` (create if missing).

**Produces:**
- `Settings.applied: Boolean = true`; `SettingsRepository.setApplied(on: Boolean)` (key
  `applied_notification`); `SettingsViewModel.setApplied(on: Boolean)`.
- `CvSeenStore.appliedSeen(): Set<Long>?` and `setAppliedSeen(ids: Set<Long>)` (key
  `applied_seen`, a JSON list; missing or unreadable → `null`).
- `MeScreen(…, applied: Boolean, onApplied: (Boolean) -> Unit)`: a second
  `ChoiceSwitch` On | Off, "Applied notification", under "Morning notification".

- [ ] **Step 1: Tests:** default `applied == true`; `setApplied(false)` comes back false;
  the store round-trips `{3, 7}`, starts `null`, reads garbage as `null`, and an empty set
  comes back empty (not `null`: "looked once, nothing by email"); Me shows "Applied
  notification" with On selected, a tap on Off calls `onApplied(false)`.
- [ ] **Step 2: Implement.** String: `me_applied` "Applied notification".
- [ ] **Step 3: Run** the app checks. **Commit:** `feat: an Applied notification switch
  on Me`.

### Task 6: the watcher posts it

Repo `job-finder-android`. **Files:** `work/CvWatcher.kt`, `work/Notifier.kt`,
`res/values/strings.xml`.

**Consumes:** `appliedNews()`, `SettingsRepository.settings`, `CvSeenStore.appliedSeen()`
/ `setAppliedSeen()`, `SavedJob.company`.

**Produces:**
- `APPLIED_CHANNEL = "applied"`, `createAppliedChannel(context)`,
  `notifyApplied(context, jobs: List<SavedJob>)`: one notification per job, tag
  `"applied"`, id `(decisionId % Int.MAX_VALUE).toInt()` (the tag keeps it apart from the
  CV ids), `setAutoCancel(true)`, tap → `MainActivity` with `EXTRA_OPEN = OPEN_SAVED`
  (request code `APPLIED_REQUEST = Int.MIN_VALUE + 1`: every tap opens the same screen);
  the `allowed()` check first.
- `CvWatcher.doWork()`: fetch `feed.saved()` once and give it to both `cvNews()` and
  `appliedNews()`; then `notifyApplied(...)` and `setAppliedSeen(...)`. The catches stay
  as they are. Its KDoc says it watches applied marks too.

- [ ] **Step 1: Implement.** Strings: `notify_applied_channel` "Applied jobs",
  `notify_applied_title` "Marked applied", `notify_applied_text` "%1$s at %2$s". Icon: the
  existing `ic_cv_ready`, as the morning one (step 16's deferred minor 4 still open).
- [ ] **Step 2: Run** the app checks (the existing `CvWatcherScheduleTest` still passes:
  no schedule change). **Commit:** `feat: the "marked applied" notification`.

### Task 7: on the Asus and the phone

- [x] Server (Asus window): back up the DB first (`job-finder backup`), then `git pull`,
  `uv sync --frozen`, `uv run job-finder init` (migrates, schema 13 → 14), restart
  `job-finder-web` and `job-finder-worker` (both refuse the new schema until restarted
  with the new code). The 07:00 collect picks up the new code by
  itself. Check: `/api/saved` rows have `applied_by` and `company`.
- [x] Phone: install the app; Me shows the second switch (On). Open the app once (the
  first look remembers). Test end to end: forward a real confirmation for a liked job to
  the alerts inbox, run `job-finder collect` by hand, wait for the next look (or reopen
  the app): one "Marked applied" notification, a tap opens Saved.
- [x] Docs: `docs/history.md` entry (rollback: server `79b579b` **and** the pre-migration
  backup, app `a728b84`), roadmap §8 item 10, `docs/architecture.md` (`applied_by`,
  `SavedRowOut`). Not on CLAUDE.md's "written by me" list: Claude wrote `appliedNews()`
  (see the Log).

## Log

- 2026-11-12, plan: written after the author's three answers (server remembers, one per
  job, own switch).
- 2026-11-12, build: Tasks 1–6 done. Server `7929c9b`, `1732cfd`; app `b8139b2`, `9345fd7`,
  `e145336`, `cf9f2cd`. Rulings: Task 5 before Task 4, so the hand-over was one pause; the
  author asked Claude to write `appliedNews()`, so it is not on the "written by me" list;
  the store test is `data/AppliedSeenTest.kt`; `MeScreenTest` picks the morning switch's
  "Off" as the first of two.
- Final review (fresh reviewer): no Critical, no Important. **Deferred minors:** (1) the
  applied part waits for `/api/cv` in the same try (a failing CV call delays it); (2) a
  DataStore `IOException` is logged as "couldn't reach the server"; (3) the app-open look
  and a 15-minute look can buzz twice (`setOnlyAlertOnce(true)`, as step 16's minor 1);
  (4) without the permission, the news is remembered and gone (as the CV news); (5) no
  CHECK ties `applied_by` to `applied_at` (the only writer sets both).
- 2026-11-13, deploy: the pull and the migration (schema 14) had already run on
  2026-11-12 before the PC went off, so the 2026-11-13 backup is schema 14; the
  pre-migration one is `/srv/job-finder-backups/job-finder-2026-11-12.db`. Web and
  worker restarted; `/api/saved` sends `applied_by` and `company`; app `6de4cb1`
  installed, the Me switch is there (On). **End-to-end test still open:** a confirmation
  forwarded by hand does not count (the sender is then the author and profession.hu's
  DKIM is gone, so it is skipped as "no alert parser"); only the Gmail filter's
  automatic forward does. Decision 1 (marked by hand 2026-11-10) was unmarked for the
  test and restored with its date. The next real profession.hu application is the test.
