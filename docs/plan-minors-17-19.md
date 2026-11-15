# The deferred minors of steps 17 and 19 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** fix step 17's minor 5 (server) and step 19's three deferred minors (app) in one
go.

**Architecture:** server: migration 16 adds two triggers that refuse `applied_by` without
`applied_at`. A CHECK would mean rebuilding `decisions`, and with `foreign_keys = ON` a
`DROP TABLE decisions` deletes every tailored CV and AI request that hangs off it. The
migration runner learns to keep a trigger's `BEGIN … END` in one statement. App: both looks
remember first and post after; `CvLook` notes when the permission went off, and after a
block of a day or more its first look only remembers; a pull during a quiet load shows its
spinner and queues a non-quiet load.

**Tech Stack:** Python 3.12, SQLite (server `job-finder`, branch `feat/minors` from `main`);
Kotlin, WorkManager, DataStore, Robolectric (app `job-finder-android`, branch `feat/minors-2`
from `main` `8bc9523`).

**Spec:** the minors as the Logs word them: `docs/plan-android-step-19.md` ("Final: minor
(deferred)", three) and `docs/plan-android-step-17.md` (minor 5). Each is quoted in its
task.

## Global Constraints

- Server: the five checks (CLAUDE.md) before every commit. Migration
  `0016_applied_by_needs_at.sql`, `LATEST_VERSION == 16`. `web` imports nothing new. No API
  change.
- App checks before every commit (PowerShell, in the app folder):
  `.\gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`. Test-first.
- App: no new strings, no new dependency. Notification texts, channels, tags and ids stay
  the same.
- Test jobs are made up ("Minta Kft."), never a real ad.
- The two repos don't depend on each other: either one can ship first.

## Review Focus

1. **The live DB already has a row with `applied_by` but no `applied_at`** → the
   migration clears that `applied_by` and doesn't fail. Test
   `test_migration_16_ties_applied_by_to_applied_at` (Task 1).
2. **Old marks (`applied_at` set, `applied_by` NULL, from before 14)** → still allowed.
   Same test.
3. **Permission off for an hour, then on** → the news still comes (step 19's ruling stays).
   Test `aShortBlockStillAnnounces` (Task 3).
4. **The catch-up look fails halfway (`/api/cv` down)** → the next look is still quiet, so
   no flood. Test `aFailedCatchUpStaysQuiet` (Task 3).
5. **A quiet poll fails while a pull waits** → you see the spinner, then the pull's own
   answer, not "refresh failed" from the poll. Test
   `aPullAfterAFailedQuietLoadShowsItsOwnAnswer` (Task 4).

---

### Task 1: server — `applied_by` only with `applied_at` (step 17, minor 5)

The minor: "no CHECK ties `applied_by` to `applied_at`; the only writer sets both."

**Files:**
- Create: `src/job_finder/db/migrations/0016_applied_by_needs_at.sql`
- Modify: `src/job_finder/db/migrate.py` (`_statements`)
- Test: `tests/test_db.py`

**Produces:** triggers `decisions_applied_by_needs_at_insert` (BEFORE INSERT) and
`decisions_applied_by_needs_at_update` (BEFORE UPDATE OF `applied_by`, `applied_at`). Each
fires `WHEN NEW.applied_by IS NOT NULL AND NEW.applied_at IS NULL` and does
`SELECT RAISE(ABORT, 'applied_by needs applied_at')`. Python sees `sqlite3.IntegrityError`.

- [ ] **Step 1: Write the failing tests** in `tests/test_db.py`:
  - The pin in `test_migrate_is_idempotent` becomes `== 16`.
  - `test_statements_keep_a_trigger_whole`: `_statements("CREATE TABLE t (a);\nCREATE
    TRIGGER x BEFORE INSERT ON t BEGIN SELECT 1; SELECT 2; END;\n-- a comment; with a
    semicolon\n")` has length 2, and the second item starts with `CREATE TRIGGER` and ends
    with `END`.
  - `test_migration_16_ties_applied_by_to_applied_at`: a schema-15 DB, profile 1, three
    liked decisions: (a) `applied_at` set, `applied_by` NULL; (b) both set (`'email'`);
    (c) `applied_by = 'hand'`, `applied_at` NULL (still possible at 15). Migrate → (a) and
    (b) unchanged, (c)'s `applied_by` is NULL. Then each of these raises
    `sqlite3.IntegrityError`: an INSERT with `applied_by = 'email'` and no `applied_at`;
    `UPDATE … SET applied_at = NULL` on (b); `UPDATE … SET applied_by = 'hand'` on an
    unapplied row. Then `mark_applied(..., by="hand")` on that row works and sets both.
- [ ] **Step 2: Run** `uv run pytest tests/test_db.py`: FAIL (pin 15, no triggers;
  `_statements` cuts the trigger in three).
- [ ] **Step 3: Implement** `_statements(sql: str) -> list[str]`: split on `;` as now, but
  keep adding pieces until `sqlite3.complete_statement()` says the statement is complete;
  leftover text that is only whitespace or comments is dropped. Migration 16: a comment
  (why triggers, not a CHECK: the rebuild's `DROP TABLE` would cascade), the cleanup
  `UPDATE decisions SET applied_by = NULL WHERE applied_at IS NULL AND applied_by IS NOT
  NULL`, then the two triggers. Fix any other test that pins schema 15.
- [ ] **Step 4: Run** the five checks. **Commit:** `feat(db): applied_by only with
  applied_at (migration 16)`.

### Task 2: app — remember first, post after (step 19, minor c)

The minor: "a post, then a failed store write → the same notification again on the next
look (disk fault only)."

**Files:**
- Modify: `work/MorningLook.kt`, `work/CvLook.kt` (paths under
  `app/src/main/java/io/github/tardosakan/jobfinder/`)
- Create (test): `work/WriteFailingStore.kt`
- Test: `work/MorningLookTest.kt`, `work/CvLookTest.kt`

**Produces (test helper):** `internal class WriteFailingStore(private val real:
DataStore<Preferences>) : DataStore<Preferences>` with `var failing = true`. `data` reads
`real`; `updateData` throws `IOException("disk")` while `failing`, otherwise passes to
`real`.

- [ ] **Step 1: Write the failing tests:**
  - `MorningLookTest.aFailedRememberPostsNothing`: the look over a `WriteFailingStore` →
    0 mornings, log `["Morning watcher couldn't use its settings"]`. Then `failing =
    false`, `look()` → 1 morning.
  - `CvLookTest.aFailedRememberPostsNothing`: set things up on the real store (as `look()`
    does), then run the look over a `WriteFailingStore` of it → 0 applied posts, the log
    has `"CV watcher couldn't use its settings"`. Then `failing = false`, `look()` → 1
    applied post.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest --tests "*LookTest"`: both FAIL
  (posted before the write).
- [ ] **Step 3: Implement:** `MorningLook`: on POST or QUIET, `setLastAnnounced` first,
  then `notices.morning()` on POST only. `CvLook`: `setAppliedSeen(ids)` before
  `notices.applied`, and `setSeen(now)` before `notices.cv`. Update both KDocs: a failed
  write posts nothing and the news comes on the next look. The cost: if the app dies
  between the write and the post, that one notification is lost.
- [ ] **Step 4: Run** all app checks: PASS. **Commit:** `fix(notices): remember first, then
  post, so a failed write never posts twice`.

### Task 3: app — a long block ends quietly (step 19, minor a)

The minor: "permission off for weeks, then on → the first look posts every CV/applied
change from the gap at once (fresh installs are safe)."

**Files:**
- Create: `work/CatchUp.kt`
- Modify: `work/CvLook.kt` (an internal constructor with a clock, as `MorningLook`),
  `data/CvSeenStore.kt`
- Test: `work/CatchUpTest.kt`, `work/CvLookTest.kt`

**Interfaces:**
- Produces:
  - `CvSeenStore.blockedSince(): LocalDateTime?` and
    `setBlockedSince(at: LocalDateTime?)` (key `"notices_blocked_since"`, an ISO string;
    `null` removes it; an unreadable value reads as `null`).
  - `val QUIET_AFTER: Duration = Duration.ofDays(1)` and
    `fun quietCatchUp(blockedSince: LocalDateTime?, now: LocalDateTime): Boolean`. True when
    the permission was off since [blockedSince] for at least [QUIET_AFTER].

- [ ] **Step 1: Write the failing `CatchUpTest`** (your function):

```kotlin
private val t0 = LocalDateTime.of(2026, 11, 1, 9, 0)
@Test fun neverBlocked() = assertFalse(quietCatchUp(null, t0))
@Test fun justUnderADay() = assertFalse(quietCatchUp(t0, t0.plusHours(23).plusMinutes(59)))
@Test fun exactlyADay() = assertTrue(quietCatchUp(t0, t0.plusDays(1)))
@Test fun weeks() = assertTrue(quietCatchUp(t0, t0.plusWeeks(3)))
```

- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest --tests "*CatchUpTest"`: FAIL (does
  not compile). Prepare `work/CatchUp.kt`: `QUIET_AFTER`, the signature, a KDoc (why: news
  from weeks ago is no news; a short block still announces, as step 19 ruled), and
  `TODO("your function")`.
- [ ] **Step 3: The author writes `quietCatchUp`'s body** (Claude first explains `null`
  checks and `Duration.between` for a beginner, with a small example). Tests: PASS.
- [ ] **Step 4: Write the failing `CvLookTest` tests** (the clock is settable; the
  email-marked job and the empty applied seen set as now):
  - `aLongBlockCatchesUpQuietly`: `allowed = false`, look at t0; `allowed = true`, look at
    t0 + 25 h → 0 applied posts, `appliedSeen()` is `{7}`, `blockedSince()` is `null`; one
    more look → still 0.
  - `aShortBlockStillAnnounces`: blocked at t0, allowed at t0 + 2 h → 1 applied post.
  - `theBlockCountsFromItsFirstLook`: blocked at t0 and again at t0 + 20 h, allowed at
    t0 + 25 h → 0 posts.
  - `aFailedCatchUpStaysQuiet`: blocked at t0; at t0 + 25 h `/api/saved` fails → 0 posts,
    `blockedSince()` still t0; at t0 + 26 h it works → 0 posts.
- [ ] **Step 5: Run** them: FAIL.
- [ ] **Step 6: Implement** in `CvLook.lookNow()`, inside the existing `try`:
  - Not allowed: store `now` as `blockedSince` only if none is stored yet, then return.
  - Allowed: `quiet = quietCatchUp(blockedSince, now)`. When quiet, use `null` as the
    applied seen set and `emptyMap()` as the CV map. These are the first-look rules of
    `appliedNews` and `cvNews`, so they remember everything and announce nothing.
  - `setBlockedSince(null)` only at the very end, after the CV part's write. A look that
    stops early stays quiet next time.
  - Update the class KDoc.
- [ ] **Step 7: Run** all app checks: PASS. **Commit:** `fix(cv-watcher): after a day or
  more without the permission, the first look only remembers`.

### Task 4: app — a pull during a quiet load (step 19, minor b)

The minor: "a pull during a quiet poll load shows no spinner; if the queued quiet load
fails, 'refresh failed' shows for a refresh not seen running."

**Files:**
- Modify: `ui/saved/SavedViewModel.kt` (`refresh`, the load's end, `loadFailed`)
- Test: `ui/saved/SavedViewModelTest.kt`

- [ ] **Step 1: Write the failing tests** (gates as in `aRefreshDuringALoadLoadsAgainAfter`:
  the first load waits on `gate1`; set `api.savedGate = gate2` before completing `gate1`,
  so the queued load waits too):
  - `aPullDuringAQuietLoadShowsTheSpinner`: `refresh(quiet = true)`, then `refresh()` →
    `ready().refreshing` is true at once. Complete `gate1`, `runCurrent()` → still
    `refreshing` (the queued load runs). Complete `gate2`, `advanceUntilIdle()` →
    `refreshing` false, `refreshFailed` false, `api.savedCalls == 3`.
  - `aPullAfterAFailedQuietLoadShowsItsOwnAnswer`: as above, but `api.error` is set before
    `gate1` completes and cleared before `gate2` → after `gate1`: `refreshing` true,
    `refreshFailed` false; at the end: both false, the rows shown; the error log has the
    one failure.
  - `quietAsksStayQuiet`: `refresh(quiet = true)` twice during a load → `refreshing` stays
    false throughout.
- [ ] **Step 2: Run** `.\gradlew.bat testDebugUnitTest --tests "*SavedViewModelTest"`: the
  first two FAIL.
- [ ] **Step 3: Implement:** alongside `loadAgain`, a private `loadAgainLoud`, set by a
  non-quiet `refresh()` asked during a load. That ask turns the spinner on at once
  (`refreshing = true, refreshFailed = false`). While a loud load is queued, the running
  load's end keeps `refreshing = true` and doesn't set `refreshFailed`, on success or
  failure; a failure is still logged. The queued load runs with
  `quiet = !loadAgainLoud`; both flags are cleared. Update `refresh()`'s KDoc.
- [ ] **Step 4: Run** all app checks: PASS. **Commit:** `fix(saved): a pull during a quiet
  load shows its spinner and its own answer`.

### Task 5: review, ship, docs

- [ ] **Step 1:** one fresh reviewer (Opus) over both branches. Fix the Critical and
  Important findings; list the rest as deferred minors in this Log.
- [ ] **Step 2: Server:** merge `feat/minors` into `main`, push. **Asus** (a migration, so
  a maintenance window outside 06:25–07:40, `docs/plan-deploy-asus.md` "Updating later"):
  first count the rows the cleanup will touch,
  `sqlite3 data/job-finder.db "SELECT count(*) FROM decisions WHERE applied_by IS NOT
  NULL AND applied_at IS NULL"` (expected 0). Then stop the timers, `web` and `worker`,
  take a backup, `git pull`, `uv sync --frozen`, `uv run job-finder init` (→ 16), and
  start everything again. Check: the app's Saved loads.
- [ ] **Step 3: App:** merge `feat/minors-2` into `main`, push. Install on the phone
  (Android Studio, cable). Check: Saved, pull while it loads → the spinner shows.
- [ ] **Step 4:** this plan's Log (rulings, deferred minors), `docs/history.md`,
  CLAUDE.md "Where we are", the "your function" list (`quietCatchUp()`). Commit `docs:
  the minors of steps 17 and 19 done`, push; then /graphify . --update.

## Log
