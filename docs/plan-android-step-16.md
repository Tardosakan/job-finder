# Android step 16: the morning notification — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** after 8:00 on a morning whose run delivered new jobs, the phone shows one
"New jobs are in" notification; a tap opens the Feed. First part of roadmap §8 item 10.

**Architecture:** the server's `/api/status` adds the run's start as an ISO date-time. The
app gets a `MorningWatcher` (WorkManager, every 15 minutes while online, like `CvWatcher`)
that asks `/api/status` after 8:00 and lets one pure function, `shouldAnnounce()`, decide.
The last announced day and an on/off switch live in the app's DataStore.

**Tech Stack:** Python 3.12, FastAPI (server); Kotlin, Jetpack Compose, WorkManager + Hilt,
DataStore, Retrofit (app `job-finder-android`).

**Spec:** `docs/superpowers/specs/2026-11-12-morning-notification-design.md` (approved
2026-11-12).

## Global Constraints

- At most **one** morning notification a day; never after a `failed` run.
- Notify only when: the switch is on, it is 08:00 or later (phone time), the run started
  **today**, level `ok` or `warning`, `new > 0`, nothing announced today.
- Text: title "New jobs are in", text "Take a look"; channel "Morning jobs"; tap → Feed.
- Server: the API change is additive (`started` is a new field; nothing renamed); no
  migration; `web` imports nothing new. The five checks.
- App: `started` has a default, so the app still parses an older server (and then never
  announces). The app checks: `gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug`. Tests use fixed times, never the real clock.
- No permission → no notification, no crash (`notify()`'s existing check).

## Review Focus

1. **Time zones:** the Asus sends `2026-11-13T07:00:12+01:00`; the phone compares in its
   own zone. Test: parsing a `+01:00` string gives that local date-time (Task 2).
2. **Older server** (no `started`): parses, `started == null`, `shouldAnnounce` → false
   (Tasks 2, 3).
3. **Run still going at 8:00**, done at 8:20: the 8:00 look stays quiet, the next one
   announces. Test: `going` → false, the same run as `ok` → true (Task 3).
4. **Yesterday's run** seen at 08:05 (today's run never started): quiet. Test (Task 3).
5. **Switch off and on again** after the day's notification: no second one. Test: the
   last announced day is today → false (Task 3).

---

### Task 1: the server sends the run's start

Repo `job-finder`. **Files:** `src/job_finder/web/app.py` (`RunStatus`, `run_status`,
`api_status`), `src/job_finder/web/api.py` (`RunOut`); test `tests/test_api.py`.

**Produces:** `RunOut.started: str`, ISO 8601 with offset, seconds precision
(`2026-11-13T07:00:12+01:00`), after `problems` in the JSON.

- [x] **Step 1: Test:** `test_api_status_sends_the_run` expects the extra key
  `"started": started.isoformat(timespec="seconds")`.
- [x] **Step 2: Run** `uv run pytest tests/test_api.py -k api_status`: FAIL (no `started`).
- [x] **Step 3: Implement:** `RunStatus.started: str` (`started.isoformat(timespec="seconds")`
  in `run_status()`), `RunOut.started: str`, passed through in `api_status`. The HTML
  pages ignore it.
- [x] **Step 4: Run** the five checks. **Commit:** `feat: /api/status sends the run's start`.

### Task 2: the app reads the start

Repo `job-finder-android`. **Files:** `data/network/StatusDto.kt` (`RunDto`),
`model/RunStatus.kt`, `data/FeedRepository.kt` (`toStatus()`); test
`data/FeedRepositoryTest.kt`.

**Produces:** `RunStatus.started: LocalDateTime?`: the start in the phone's zone; `null`
when missing or unreadable.

- [x] **Step 1: Tests** (`FeedRepositoryTest`):
  - `statusReadsTheStartInThePhonesZone`: with the default zone set to `Europe/Budapest`,
    `"2026-11-13T07:00:12+01:00"` → `LocalDateTime.of(2026, 11, 13, 7, 0, 12)`; with
    `UTC`, the same string → `06:00:12`. (Restore the default zone after.)
  - `statusWithoutStartIsNull`: a `RunDto` without `started` → `started == null`.
  - `statusWithBadStartIsNull`: `"Today 07:00"` → `null`, no exception.
- [x] **Step 2: Implement:** `RunDto.started: String? = null`;
  `RunStatus.started: LocalDateTime? = null` (last parameter, so existing callers stay);
  in `toStatus()`: `OffsetDateTime.parse(s).atZoneSameInstant(ZoneId.systemDefault())
  .toLocalDateTime()`, `null` on `DateTimeParseException`.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: the app reads the run's start`.

### Task 3: the rule — **your function** `shouldAnnounce()`

Repo `job-finder-android`. **Files:** create `work/MorningNews.kt`; test
`work/MorningNewsTest.kt`.

**Produces:**

```kotlin
/** The morning notification's earliest time. */
val MORNING_AT: LocalTime = LocalTime.of(8, 0)

/**
 * Whether to post "New jobs are in" now. True only when all hold:
 * - [on]: Me's switch is on;
 * - [now] is [MORNING_AT] or later;
 * - [run] exists, its `started` is known and on [now]'s date;
 * - its level is OK or WARNING (WARNING still delivered jobs);
 * - its `new` is more than 0;
 * - [lastAnnounced] (the day of the last notification) is not [now]'s date.
 */
fun shouldAnnounce(
    on: Boolean,
    now: LocalDateTime,
    run: RunStatus?,
    lastAnnounced: LocalDate?
): Boolean
```

Claude writes the file with the KDoc, the signature, `TODO("your function")` as the body,
and the tests; the author writes the body (CLAUDE.md, "How I like to work").

- [x] **Step 1: Tests** (`MorningNewsTest`), with a helper
  `run(level = RunLevel.OK, started = LocalDateTime.of(2026, 11, 13, 7, 0), new = 5)` and
  `now = LocalDateTime.of(2026, 11, 13, 8, 5)` unless the test says otherwise:
  - `aGoodRunWithNewJobsAfterEight` → true
  - `aWarningRunStillCounts` (WARNING) → true
  - `lateInTheDayStillCounts` (now 23:00) → true
  - `beforeEight` (now 07:59) → false; `exactlyEight` (08:00) → true
  - `switchedOff` (`on = false`) → false
  - `failed`, `going`, `stuck` (each level) → false
  - `noNewJobs` (`new = 0`) → false
  - `yesterdaysRun` (started 2026-11-12 23:59) → false
  - `noRunYet` (`run = null`) → false; `startUnknown` (`started = null`) → false
  - `alreadyAnnouncedToday` (`lastAnnounced = 2026-11-13`) → false;
    `announcedYesterday` (2026-11-12) → true
  - `aRunGoingAtEightThenDone`: GOING → false, then the same run as OK → true
- [x] **Step 2: Run** `gradlew.bat testDebugUnitTest --tests "*MorningNewsTest"`: FAIL
  (`TODO`). Hand over to the author with a beginner's walk-through of the pieces they need
  (`&&`, `?.`, `toLocalDate()`, comparing `LocalTime`).
- [x] **Step 3: The author writes the body.** Run the tests: PASS.
- [x] **Step 4: Run** the app checks. **Commit:** `feat: when the morning notification
  speaks (shouldAnnounce, written by the author)`.

### Task 4: the switch on Me and the remembered day

Repo `job-finder-android`. **Files:** `model/Settings.kt`, `data/SettingsRepository.kt`,
`ui/SettingsViewModel.kt`, `ui/me/MeScreen.kt`, `ui/me/MeRoute.kt`, create
`data/MorningStore.kt`, `res/values/strings.xml`; tests `SettingsRepositoryTest.kt`,
`SettingsViewModelTest.kt`, `ui/me/MeScreenTest.kt`, create `data/MorningStoreTest.kt`.

**Produces:**
- `Settings.morning: Boolean = true`; `SettingsRepository.setMorning(on: Boolean)`
  (key `morning_notification`, boolean); `SettingsViewModel.setMorning(on: Boolean)`.
- `MorningStore` (`@Singleton`, same DataStore): `suspend fun lastAnnounced(): LocalDate?`,
  `suspend fun setLastAnnounced(day: LocalDate)` (key `morning_announced`, ISO text;
  unreadable → `null`).
- `MeScreen(…, morning: Boolean, onMorning: (Boolean) -> Unit)`: a "Notifications"
  section under Appearance with a "Morning notification" `ChoiceSwitch` On | Off.

- [x] **Step 1: Tests:** settings default `morning == true`; `setMorning(false)` comes back
  false; the store round-trips `2026-11-13`, starts `null`, reads garbage as `null`; Me
  shows "Morning notification" with On selected, a tap on Off calls `onMorning(false)`.
- [x] **Step 2: Implement.** Strings: `me_notifications` "Notifications",
  `me_morning` "Morning notification", `me_on` "On", `me_off` "Off".
- [x] **Step 3: Run** the app checks. **Commit:** `feat: a Morning notification switch on Me`.

### Task 5: the watcher and the notification

Repo `job-finder-android`. **Files:** create `work/MorningWatcher.kt`; modify
`work/Notifier.kt`, `work/CvNews.kt` (`OPEN_FEED`, `openKey`), `MainActivity.kt`,
`res/values/strings.xml`; tests `work/CvNewsTest.kt`, create
`work/MorningWatcherScheduleTest.kt`.

**Consumes:** `FeedRepository.status()`, `shouldAnnounce()`, `MORNING_AT`,
`SettingsRepository.settings`, `MorningStore`.

**Produces:**
- `const val OPEN_FEED = "feed"`; `openKey(OPEN_FEED, -1) == FeedKey`.
- `MORNING_CHANNEL = "morning"`, `createMorningChannel(context)`,
  `notifyMorning(context)`: tag `"morning"`, id 0 (the tag keeps it apart from the CV ids),
  `setAutoCancel(true)`, tap → `MainActivity` with `EXTRA_OPEN = OPEN_FEED`; the same
  permission check as `notify()`.
- `MorningWatcher` (`@HiltWorker`, `CoroutineWorker`), `MorningWatcher.schedule(context)`:
  unique periodic work `"morning-watcher"` (15 min, `CONNECTED`, `KEEP`) and unique
  one-time `"morning-watcher-now"` (`KEEP`); called in `MainActivity` beside
  `CvWatcher.schedule(this)`.
- `doWork()`: `now = LocalDateTime.now()`; before `MORNING_AT` → `success` without a
  network call; otherwise `status()`, and when `shouldAnnounce(...)` → `notifyMorning()`
  then `setLastAnnounced(now.toLocalDate())`. `IOException`, `HttpException`,
  `SerializationException` → `ErrorLog`, `success` (the next look tries again), as in
  `CvWatcher`. `feed == null` (no server address) → `success`.

- [x] **Step 1: Tests:** `openKey(OPEN_FEED, -1) == FeedKey`; after `schedule()` (the
  `CvWatcherScheduleTest` set-up), `"morning-watcher"` and `"morning-watcher-now"` are
  enqueued, and a second `schedule()` adds none.
- [x] **Step 2: Implement.** Strings: `notify_morning_channel` "Morning jobs",
  `notify_morning_title` "New jobs are in", `notify_morning_text` "Take a look". Icon: the
  existing `ic_cv_ready` unless the author wants a new one.
- [x] **Step 3: Run** the app checks. **Commit:** `feat: the morning notification`.

### Task 6: on the Asus and the phone

- [x] Server: push, then on the Asus `git pull`, `uv sync --frozen`, restart
  `job-finder-web` (no migration: schema stays 13; no backup needed beyond the nightly one).
  Check: `curl` the status from the phone's tailnet or open `/api/status`: `run.started` is there.
- [x] Phone: install the app; Me shows the switch (On). Next morning after 8:00: one
  notification, a tap opens the Feed; nothing more that day (switching Off and On again
  doesn't bring a second one).
- [x] Docs: `docs/history.md` entry (rollback: server code `8bf2639`, app `456ffc5`;
  no DB restore needed), roadmap §8 item 10, `docs/architecture.md` (`RunOut.started`),
  CLAUDE.md's "written by me" list (`shouldAnnounce()`).

## Log

- 2026-11-12, plan: the spec's run **id** is left out: "nothing announced today" (the
  remembered day) already covers "this run was announced", so the server sends only
  `started`. The spec's HU/EN strings: the app's strings are English only, so English.
- 2026-11-12, build: the author asked Claude to write `shouldAnnounce()`, so it is not on
  CLAUDE.md's "written by me" list. Rulings: `openFeed()` and `openFromNotification()` in
  `navigation/Keys.kt` (the plan named `FeedKey` but not how the stack gets there); the day
  is remembered even without the notification permission; `MeScreenTest` scrolls to the
  new card; no `values-hu` (the app is English only).
- Final review (fresh reviewer): no Critical. Fixed: the tap showed yesterday's cards when
  the app stayed in memory overnight (the tap now reloads the Feed and the run).
  **Deferred minors:** (1) the app-open look and a 15-minute look at once can buzz twice
  (`setOnlyAlertOnce(true)` or a check-and-set in the store); (2) opening the app after
  8:00 before any periodic look posts the notification while the Feed is already open;
  (3) a DataStore `IOException` is logged as "couldn't reach the server"; (4) the small icon
  reuses `ic_cv_ready`.
- Deployed 2026-11-12: server `79b579b`, app `a728b84`; `/api/status` shows `started`; the
  first notification came on opening the app (deferred minor 2, as expected).
