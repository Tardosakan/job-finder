# Android step 19: the deferred minors of steps 16–18 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** fix the deferred minors that the Logs of `docs/plan-android-step-16.md`,
`docs/plan-android-step-17.md` and `docs/plan-android-step-18.md` list, in one step.

**Architecture:** app only. The two watchers' bodies move into two `@Singleton` classes
(`MorningLook`, `CvLook`) that tests can run without WorkManager: each holds a `Mutex`,
so two looks at once (the app-open one and a 15-minute one) run one after the other, and
the second finds the news already remembered. What touches Android (permission, "is the
app open", posting) goes behind one small interface, `Notices`. Storage errors get their
own log line. The add form and Saved get four small fixes.

**Tech Stack:** Kotlin, Jetpack Compose, WorkManager, Hilt, DataStore, Robolectric
(app `job-finder-android`, branch `feat/minors` from `main` `91e62d0`).

**Spec:** the Logs named in the Goal (each minor quoted in its task below).

## Not in this step

- Step 17's minor 5 (no CHECK ties `applied_by` to `applied_at`): a server migration;
  the only writer sets both. Left as it is.
- `docs/plan-filters-form.md` and `docs/plan-ci.md` minors: server, not Android.

## Global Constraints

- App checks before every commit (PowerShell, in the app folder):
  `.\gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`. Test-first.
- No server change and no new strings (log lines are English text in code, as now).
- The notification texts, channels, tags and ids stay as they are.
- New dependency: `androidx.lifecycle:lifecycle-process`, `version.ref =
  "lifecycleRuntimeKtx"` (same as the other lifecycle libraries), as
  `androidx-lifecycle-process` in `gradle/libs.versions.toml`.
- Test jobs are made up ("Minta Kft.", "Példa Kft."), never a real ad.

## Review Focus

1. **The app-open look and a 15-minute look at the same moment** → one "New jobs are in",
   one "Marked applied" per job. Tests `twoLooksAtOncePostOnce` (Task 1) and
   `twoLooksAtOnceAnnounceOnce` (Task 2).
2. **The permission comes back later the same morning** → "New jobs are in" still comes
   that day (the day was not used up while it was off). Test `noPermissionKeepsTheDay`
   (Task 1).
3. **`/api/cv` fails while a confirmation email marked a job** → "Marked applied" still
   comes. Test `appliedNewsWithoutTheCvAnswer` (Task 2).
4. **A poll's load is running when Remove/Edit/Add finishes** → the list loads once more
   afterwards. Test `aRefreshDuringALoadLoadsAgainAfter` (Task 4).
5. **A clip that is an image or a file** → Paste adds nothing (no `content://` text).
   Test `pasteOfANonTextClipAddsNothing` (Task 3).

---

### Task 1: the morning look (step 16 minors 1–4)

The minors: (1) the app-open look and a 15-minute look at once can buzz twice; (2) opening
the app after 8:00 posts the notification while the Feed is already open; (3) a DataStore
`IOException` is logged as "couldn't reach the server"; (4) the small icon reuses
`ic_cv_ready`.

**Files:**
- Create: `work/Notices.kt` (interface + `AndroidNotices`), `work/StoreFailed.kt`,
  `work/MorningLook.kt`, `work/MorningStep.kt`
- Modify: `work/MorningWatcher.kt` (calls `MorningLook.look()`), `work/Notifier.kt`
  (`allowed` becomes `internal`; morning icon), `di/AppModule.kt` (binds `Notices`),
  `gradle/libs.versions.toml`, `app/build.gradle.kts`
- Test: `work/MorningStepTest.kt`, `work/MorningLookTest.kt` (with a `FakeNotices` in
  `work/FakeNotices.kt`)

(Paths under `app/src/main/java/io/github/tardosakan/jobfinder/` and the matching
`app/src/test/...`.)

**Interfaces:**
- Produces:
  - `interface Notices { fun allowed(): Boolean; fun inFront(): Boolean; fun morning();
    fun applied(jobs: List<SavedJob>); fun cv(news: List<CvNews>) }`. `AndroidNotices`
    (`@Singleton`, `@ApplicationContext`) calls `allowed(context)`, `notifyMorning`,
    `notifyApplied`, `notify`; `inFront()` is
    `ProcessLifecycleOwner.get().lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)`.
  - `class StoreFailed(cause: IOException) : Exception(cause)` and
    `suspend fun <T> stored(block: suspend () -> T): T` (rethrows an `IOException` from
    `block` as `StoreFailed`).
  - `enum class MorningStep { POST, QUIET, NOTHING }`,
    `fun morningStep(announce: Boolean, inFront: Boolean, allowed: Boolean): MorningStep`.
  - `@Singleton class MorningLook @Inject constructor(feed: FeedRepository?, settings:
    SettingsRepository, morning: MorningStore, notices: Notices, errorLog: ErrorLog,
    clock: () -> LocalDateTime = LocalDateTime::now)` with `suspend fun look()`.

- [x] **Step 1: Write the failing tests for `morningStep` (your function).**

```kotlin
@Test fun nothingToSay() = assertEquals(NOTHING, morningStep(false, inFront = false, allowed = true))
@Test fun appOpenRemembersQuietly() = assertEquals(QUIET, morningStep(true, inFront = true, allowed = true))
@Test fun appOpenWithoutPermissionToo() = assertEquals(QUIET, morningStep(true, inFront = true, allowed = false))
@Test fun noPermissionWaits() = assertEquals(NOTHING, morningStep(true, inFront = false, allowed = false))
@Test fun closedAndAllowedPosts() = assertEquals(POST, morningStep(true, inFront = false, allowed = true))
```

- [x] **Step 2: Run** `.\gradlew.bat testDebugUnitTest --tests "*MorningStepTest"`.
  Expected: FAIL (does not compile: `morningStep` missing). Then prepare
  `work/MorningStep.kt`: the enum, the signature, a KDoc with the table above
  (QUIET: remember the day, post nothing — the app is open, the jobs are in front of you;
  NOTHING without permission: the day stays open, so it can still come today once
  allowed), and `TODO("your function")` as the body.

- [x] **Step 3: The author writes `morningStep`'s body** (Claude explains `when` and
  enums for a beginner with a small example first). Run the tests: PASS.

- [x] **Step 4: Write the failing `MorningLookTest`** (real DataStore in a
  `TemporaryFolder` as `MorningStoreTest`; `FakeFeedApi` for the status; `FakeNotices`
  counts posts and has settable `allowed`/`inFront`; clock fixed at 2026-11-14 08:05; a run
  started that day, OK, `new = 12`):
  - `postsOnceAndRemembersTheDay`: `look()` → 1 morning post, `lastAnnounced()` is
    2026-11-14; a second `look()` → still 1.
  - `twoLooksAtOncePostOnce`: the fake status call suspends on a `CompletableDeferred`;
    two `look()`s in `launch`, then complete it → 1 post.
  - `appOpenRemembersWithoutPosting`: `inFront = true` → 0 posts, day remembered.
  - `noPermissionKeepsTheDay`: `allowed = false` → 0 posts, `lastAnnounced()` null; then
    `allowed = true`, `look()` → 1 post.
  - `aStoreFailureIsNotAServerFailure`: a `DataStore` whose `data` throws `IOException` →
    the log has one entry whose message is `"Morning watcher couldn't use its settings"`.
  - `beforeEightAsksNothing`: clock 07:59 → the fake API saw no call.

- [x] **Step 5: Run** them: FAIL (no `MorningLook`).

- [x] **Step 6: Implement** `Notices`, `AndroidNotices` (bound in `AppModule`),
  `stored`, `StoreFailed`, `MorningLook` and the dependency. `look()` holds its
  `Mutex` for the whole look; settings and `MorningStore` calls go through `stored { }`;
  `StoreFailed` is caught and logged with the message above; the other three catches and
  their messages stay. On `POST`: `notices.morning()`, then `setLastAnnounced`; on `QUIET`:
  only `setLastAnnounced`. `MorningWatcher.doWork()` becomes `look.look()` and
  `Result.success()` (inject `MorningLook`).

- [x] **Step 7:** `notifyMorning` uses `R.drawable.ic_cards` (the Feed's icon) as its
  small icon. Run all app checks: PASS. **Commit:** `fix(morning): one notification at a
  time, none while the app is open, store errors named, own icon`.

### Task 2: the CV and applied look (step 17 minors 1–4)

The minors: (1) the applied part waits for `/api/cv` in the same try; (2) a DataStore
`IOException` is logged as "couldn't reach the server"; (3) the app-open look and a
15-minute look can buzz twice; (4) without the permission, the news is remembered and gone
(as the CV news).

**Files:**
- Create: `work/CvLook.kt`
- Modify: `work/CvWatcher.kt` (calls `CvLook.look()`), `work/Notifier.kt` (applied icon)
- Test: `work/CvLookTest.kt`

**Interfaces:**
- Consumes: `Notices`, `stored`, `StoreFailed` (Task 1); `cvNews`, `appliedNews` as now.
- Produces: `@Singleton class CvLook @Inject constructor(feed: FeedRepository?, cvs:
  CvRepository?, seen: CvSeenStore, settings: SettingsRepository, notices: Notices,
  errorLog: ErrorLog)` with `suspend fun look()`.

- [x] **Step 1: Write the failing `CvLookTest`** (`FakeFeedApi`, `FakeCvApi`, real
  DataStore, `FakeNotices`; a liked job "Minta Kft." with `appliedBy = "email"`; applied
  seen set to `emptySet()` beforehand, so it is not the first look):
  - `twoLooksAtOnceAnnounceOnce`: the saved call suspends; two looks at once → 1 applied
    post.
  - `appliedNewsWithoutTheCvAnswer`: `/api/cv` answers 500 → 1 applied post, and the log
    has the CV failure.
  - `noPermissionKeepsTheNews`: `allowed = false` → 0 posts, `appliedSeen()` still
    `emptySet()`; then `allowed = true`, `look()` → 1 post.
  - `aStoreFailureIsNotAServerFailure`: as Task 1, message
    `"CV watcher couldn't use its settings"`.

- [x] **Step 2: Run** them: FAIL (no `CvLook`).

- [x] **Step 3: Implement** `CvLook.look()`: under its `Mutex`; if `!notices.allowed()`,
  return before reading or remembering anything (the first look after the permission
  comes still only remembers: `cvNews`'s and `appliedNews`'s first-look rules). Order:
  `feed.saved()`, then the applied part (notify, remember), then `cvs.master()` and the
  CV part, each network part in its own `try` with the existing messages, store calls
  through `stored { }`. `CvWatcher.doWork()` becomes `look.look()`.

- [x] **Step 4:** `notifyApplied` uses `R.drawable.ic_check_circle` (Saved's applied chip).
  Run all app checks: PASS. **Commit:** `fix(cv-watcher): applied news first, one look at
  a time, no news lost without the permission, store errors named`.

### Task 3: the add form (step 18 minors: cancellation, Paste)

The minors: save()'s catch for `IllegalStateException` also catches
`CancellationException`; Paste's `coerceToText` runs on the main thread and pastes a
`content://` string for a non-text clip.

**Files:**
- Modify: `ui/add/AddJobViewModel.kt`, `ui/add/AddJobScreen.kt:112-118`
- Test: `ui/add/AddJobViewModelTest.kt`, `ui/add/AddJobScreenTest.kt`

- [x] **Step 1: Write the failing tests:**
  - `clearedMidSaveLogsNothing` (ViewModel): the fake `addJob` suspends; `save()`, then
    clear the ViewModel (`viewModelStore.clear()` or `onCleared` via a `ViewModelStore`) →
    the error log is empty.
  - `pasteOfANonTextClipAddsNothing` (screen, Robolectric): the clipboard holds
    `ClipData.newRawUri("", Uri.parse("content://x/1"))`; tap Paste → `onPaste` not
    called.
  - `pasteOfTextStillWorks`: `ClipData.newPlainText("", "Minta Kft. keres…")` → `onPaste`
    gets that text.

- [x] **Step 2: Run** them: the first two FAIL.

- [x] **Step 3: Implement:** in `save()`, a `catch (e: CancellationException) { throw e }`
  before the `IllegalStateException` one. In Paste: `getItemAt(0)?.text?.toString()`
  instead of `coerceToText` (no reading of a URI, so no I/O on the main thread).

- [x] **Step 4: Run** all app checks: PASS. **Commit:** `fix(add-job): a cancelled save is
  not a fault; Paste takes text only`.

### Task 4: Saved (step 18 minors: the skipped reload, the dialogs)

The minors: a reload skipped because a poll's load is in flight can miss the new job or an
edited title until the next pull; turning the phone closes the Edit/Remove dialogs.

**Files:**
- Modify: `ui/saved/SavedViewModel.kt` (`refresh`), `ui/saved/SavedRow.kt:182-184`
- Test: `ui/saved/SavedViewModelTest.kt`, `ui/saved/SavedScreenTest.kt`

- [x] **Step 1: Write the failing tests:**
  - `aRefreshDuringALoadLoadsAgainAfter`: the fake's first `saved()` suspends; call
    `refresh(quiet = true)` meanwhile; complete the first with the old list → the fake
    saw a second `saved()` call and the state shows its list (with "Példa Kft.").
  - `oneLoadAfterManyAsks`: three refreshes during one load → exactly 2 calls in all.
  - `editDialogSurvivesTurning` and `removeConfirmSurvivesTurning`:
    `StateRestorationTester` on `SavedScreen`, open ⋮ → Edit (or Remove),
    `emulateSavedInstanceStateRestore()` → the dialog's title/text is still shown.

- [x] **Step 2: Run** them: FAIL.

- [x] **Step 3: Implement:** `refresh()` sets a private `loadAgain = true` instead of
  returning when a load is running; the load's end (success or failure) runs
  `refresh(quiet = true)` once if it was set, and clears it. In `SavedRow`, `editing` and
  `confirming` use `rememberSaveable` (the rows are keyed by `decisionId`, so each row
  keeps its own).

- [x] **Step 4: Run** all app checks: PASS. **Commit:** `fix(saved): a reload asked during
  a load comes after it; the dialogs survive turning the phone`.

### Task 5: on the phone, then the docs

- [x] **Step 1: Phone** (Android Studio, the phone on the cable): install. Check:
  the morning icon (Feed cards) on the next real "New jobs are in"; the app open after
  8:00 posts nothing; the add form's Paste with copied text; Saved: open ⋮ → Edit, turn the phone → still open.
- [x] **Step 2:** merge `feat/minors` into `main`, push.
- [x] **Step 3:** server repo: this plan's Log (rulings, deferred minors),
  `docs/history.md`, CLAUDE.md "Where we are", the "your function" list
  (`morningStep()`). Commit `docs: Android step 19 done (the deferred minors)`, push;
  then /graphify . --update.

## Log

Built 2026-11-14 on the app's `feat/minors` (`4315a0e`, `cd3bdff`, `5e0bb12`, `e9adb37`),
merged as `88ef6e3` and pushed; checked on the phone (the author: "it works"). Executed
inline (the author's choice); one fresh reviewer (Opus) at the end: no Critical, no
Important, 3 Minor. Full suite 522/522, lint and build clean. Rulings and deferred minors,
from the build ledger:

- Ruling: order T1 (up to `morningStep`), T3, T4, T2, then T1's end — the function's body
  was the author's turn; the others don't need it — cost: none, same commits.
- Ruling: the author asked Claude to write `morningStep()`'s body — not added to CLAUDE.md's
  "written by me" list (as `pasteHint` in step 18) — cost: none.
- Ruling: both looks read what they remembered before the server calls — that is what
  makes the "two looks at once" tests fail without the `Mutex` (seen: 2 posts each) —
  cost: none.
- Ruling: `MorningLook` has an internal constructor with a clock and an `@Inject` one
  without (Hilt can't inject a function) — cost: none.
- Ruling: settings reads are not wrapped in `stored { }`: `SettingsRepository` already turns
  an `IOException` into the defaults — cost: none.
- Ruling: in `CvLook` a failed `saved()` ends the look; a failed `master()` ends only the CV
  part, after the applied part ran — cost: none.
- Ruling: the non-text Paste is pinned with an Intent clip (`pasteOfAnIntentClipAddsNothing`):
  Robolectric doesn't give the `content://` text, so the raw-URI test passed before the fix
  (kept as a guard) — cost: none.
- Ruling: `Notifier.kt`'s applied icon went into Task 1's commit (one file) — cost: none.
- Final: Ruling: QUIET counts any app screen as "in front" (Me, Saved too) — the plan's
  design — cost: a skipped notification while the app was open elsewhere.
- Final: Ruling: with the permission back late (say 18:00), "New jobs are in" comes then —
  "still comes that day" — cost: a late notice.
- Final: Ruling: a `text/plain` content-URI clip is no longer pasted — text only, as planned
  — cost: rare; copy it as text.
- Final: minor (deferred): permission off for weeks, then on → the first look posts every
  CV/applied change from the gap at once (fresh installs are safe).
- Final: minor (deferred): a pull during a quiet poll load shows no spinner; if the queued
  quiet load fails, "refresh failed" shows for a refresh not seen running.
- Final: minor (deferred): a post, then a failed store write → the same notification again
  on the next look (disk fault only; now logged correctly).
- Not done here: step 17's minor 5 (a server CHECK for `applied_by`/`applied_at`).
