# Android step 6: Interested / Pass, and Undo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the job's detail gets two buttons, "Not for me" and "Interested". A tap goes
back to the Feed, the row is gone at once (before the server answers), and a snackbar
says what was saved, with "Undo". If the save fails, the row comes back where it was.
The server gains `POST /api/decisions` and `POST /api/decisions/{id}/undo`, deployed
first.

**Architecture:** server: the PWA's two routes (`decide()`, `undo()` in `web/app.py`)
get a second path under `/api/` (two decorators on the same function) and typed
response models in `web/api.py`; their JSON stays the same, so the PWA is untouched.
App: the Feed's ViewModel owns the decisions, because it owns the list that changes.
It moves up from the `FeedKey` entry to `AppNav` (the Activity's scope), so the detail
entry can reach it too; the Feed is never popped, so its lifetime doesn't change. An
optimistic update: remove the row, send, and on failure put it back (`putBack()`, your
function). What the snackbar should say is part of the state (`Ready.notice`); the
screen shows it, then tells the ViewModel it was shown (Google's "UI events as state").

**Tech stack:** no new libraries. Material 3's `SnackbarHost` / `SnackbarHostState`
(already in the Compose BOM); Retrofit's `@POST`, `@Body`, `@Headers`.

**Spec:** `docs/plan-android-app.md`, step 6 row ("Sending data, optimistic updates, a
snackbar"), decision 6 (the API's shape), decision 8 (swipes while trying are real
decisions; a slip is undone in the app, or with `job-finder swipes --clear`).

## Global constraints

- `POST /api/decisions` takes `{"posting_id": int, "swipe": "like" | "pass"}` and answers
  `DecisionOut {decision_id: int}`; `POST /api/decisions/{decision_id}/undo` answers
  `UndoneOut {undone: int}`. Errors exactly as the PWA's routes today: 404 job gone, 409
  run still reading / already decided / not the last decision, 415 not JSON, 403 no login
  or cross-site. `/decisions` and `/decisions/{id}/undo` keep working for the PWA.
- Every POST from the app sends `Content-Type: application/json`, also Undo, which has no
  body (the CSRF check answers 415 otherwise).
- The app's swipe: `enum class Swipe { LIKE, PASS }` in `model/`; on the wire `"like"` /
  `"pass"`, mapped in the repository (like `ScoreSign`).
- What a failed decision does to the row:
  | Server answer | Row | Notice |
  |---|---|---|
  | 200 | stays gone | `Liked` / `Passed`, with Undo |
  | 404 (gone) | stays gone | `Gone` |
  | 409 (already decided, run reading) | stays gone | `Refused` |
  | anything else (`IOException`, 5xx, bad JSON) | put back where it was | `SaveFailed` |
  Undo: 200 → the row is put back, no notice; 409 → `UndoRefused`; else `UndoFailed`.
- App texts (`strings.xml`), the web's words where it has them: `detail_pass` "Not for
  me"; `detail_like` "Interested"; `notice_liked` "Saved as Interested."; `notice_passed`
  "Passed."; `notice_undo` "Undo"; `notice_gone` "This job is no longer in the feed.";
  `notice_refused` "The server didn't take it. Pull down to refresh."; `notice_save_failed`
  "Couldn't save. Is Tailscale on?"; `notice_undo_refused` "Only the last decision can be
  undone."; `notice_undo_failed` "Couldn't undo. Is Tailscale on?".
- Snackbars: `Liked` / `Passed` with the Undo action, `SnackbarDuration.Long`; the rest
  without action, `Short`.
- As in steps 4–5: ViewModels hold no Android texts and don't call `Log` (`logError`);
  only `IOException`, `HttpException`, `SerializationException` are caught; a 404 or 409
  is no fault and isn't logged. App tests use made-up jobs, never the server.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the server and docs.

## Review focus

1. **Undo answers 415**: Retrofit sends no `Content-Type` on a POST without a body. →
   Task 2: `@Headers("Content-Type: application/json")` on `undo()`; a MockWebServer test
   reads the header.
2. **A double tap on "Interested"** sends two POSTs; the second's 409 replaces the Undo
   snackbar with "didn't take it". → Task 4: `closeJob()` returns whether it closed, and
   only then does the app decide; unit-tested.
3. **A pull to refresh while a save runs** brings the row back (the server hadn't saved
   it yet). → Task 3: a successful save removes the id again; a ViewModel test.
4. **Tailscale off**: the row must come back at its old place with "Couldn't save", not
   vanish. → Task 3's tests; phone check 5.
5. **Undo after the list changed** (a refresh, so the row is already back, or the list
   is shorter): no duplicate row, no crash on a too-big index. → `putBack()`'s tests.

---

### Task 1 (server): `/api/decisions` and its undo, deployed

**Files:**
- Modify: `src/job_finder/web/api.py`, `src/job_finder/web/app.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Produces: `class DecisionOut(BaseModel): decision_id: int` and
  `class UndoneOut(BaseModel): undone: int` in `api.py`; `decide()` gains
  `@app.post("/api/decisions")` and returns `DecisionOut`; `undo()` gains
  `@app.post("/api/decisions/{decision_id}/undo")` and returns `UndoneOut`.

- [x] **Step 1 (Claude Code): tests** (the `client` fixture; the first id from
  `/api/feed`; JSON POSTs as the PWA's tests send them):
  - `test_api_decide_answers_the_id`: `POST /api/decisions` `{posting_id, "pass"}` → 200,
    body is exactly `{"decision_id": <int>}`; `/api/feed` no longer has that id.
  - `test_api_decide_twice_is_409`: the same job again → 409, `"detail"` in the body.
  - `test_api_decide_unknown_job_is_404`: posting `999999` → 404.
  - `test_api_decide_needs_json`: the same body as form data → 415.
  - `test_api_undo_brings_the_job_back`: decide, then `POST
    /api/decisions/{id}/undo` with `Content-Type: application/json` and no body → 200,
    `{"undone": id}`; the id is back in `/api/feed`.
  - `test_api_undo_not_the_last_is_409`: two decisions, undo the first → 409.
- [x] **Step 2:** FAIL (404s on the new paths).
- [x] **Step 3 (Claude Code): the models and the second decorators.** The PWA's tests in
  `tests/test_web.py` stay green unchanged (same JSON).
- [x] **Step 4:** PASS; the five checks; commit `feat(api): POST /api/decisions and its
  undo`, push.
- [x] **Step 5 (Asus): deploy**, web-only (`docs/plan-deploy-asus.md`): pull, restart
  `job-finder-web`. Claude gives the commands one at a time. Rollback target: the commit
  before Task 1.
- [x] **Step 6 (WSL, dev PC on the tailnet): a harmless try.** `curl -i -X POST
  https://asus.<tailnet>.ts.net/api/decisions -H 'Content-Type: application/json' -d
  '{"posting_id": 1, "swipe": "pass"}'` → 404 "This job is no longer listed" (job 1 is
  long gone, so nothing is saved). The real decisions come in Task 4's phone check.

### Task 2 (app): sending a decision — DTOs, API, repository

New ideas: `@POST` with `@Body` (Retrofit turns the object into JSON; ≈ `PostAsJsonAsync`
in C#); `@Headers` for a fixed header; a function that returns nothing (`Unit`) but can
still fail.

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/model/Swipe.kt`,
  `…/data/network/DecisionDto.kt`
- Modify: `…/data/network/FeedApi.kt`, `…/data/FeedRepository.kt`,
  `app/src/test/…/data/FakeFeedApi.kt`
- Test: `…/data/network/FeedApiTest.kt`, `…/data/FeedRepositoryTest.kt`

**Interfaces:**
- Produces: `enum class Swipe { LIKE, PASS }`; `@Serializable data class DecisionInDto(
  @SerialName("posting_id") val postingId: Long, val swipe: String)`,
  `@Serializable data class DecisionDto(@SerialName("decision_id") val decisionId: Long)`;
  on `FeedApi`: `@POST("api/decisions") suspend fun decide(@Body body: DecisionInDto):
  DecisionDto` and `@Headers("Content-Type: application/json")
  @POST("api/decisions/{id}/undo") suspend fun undo(@Path("id") decisionId: Long)` (the
  answer's body is not read); on `FeedRepository`: `suspend fun decide(id: Long, swipe:
  Swipe): Long` (the decision's id) and `suspend fun undo(decisionId: Long)`.
- Produces (tests): `FakeFeedApi` records `val decided: MutableList<DecisionInDto>` and
  `val undone: MutableList<Long>`, answers `decide()` with `var decisionId: Long = 1`,
  and gains `var saveError: Exception? = null`, thrown by `decide()` and `undo()` (kept
  apart from `error`, so a test can fail a save while the feed loads).

- [x] **Step 1 (Claude Code): tests.** `FeedApiTest` (MockWebServer):
  `decideSendsJson` (path `/api/decisions`, method POST, body parses to `posting_id` 42 /
  `swipe` "like", `Content-Type` starts with `application/json`; the answer
  `{"decision_id": 7}` → 7); `undoSendsJsonWithNoBody` (path `/api/decisions/7/undo`,
  POST, `Content-Type` starts with `application/json`, body size 0) — Review focus 1.
  `FeedRepositoryTest`: `decide(42, Swipe.PASS)` sends `"pass"` and returns the fake's id;
  `undo(7)` reaches the fake; a `saveError` reaches the caller.
- [x] **Step 2:** FAIL (doesn't compile).
- [x] **Step 3 (Claude Code): the enum, the DTOs, the API, the repository.**
- [x] **Step 4:** PASS; the checks; commit `feat: sending decisions and undo`.

### Task 3 (app): the optimistic Feed — `putBack()` (your function) and the ViewModel

New ideas: an optimistic update (change the screen first, undo the change if the server
says no); a message as part of the state, cleared once shown; inserting into a read-only
list by building a new one.

**Files (app repo):**
- Modify: `…/ui/feed/FeedUiState.kt`, `…/ui/feed/FeedViewModel.kt`
- Test: `app/src/test/…/ui/feed/FeedUiStateTest.kt`, `…/ui/feed/FeedViewModelTest.kt`

**Interfaces:**
- Consumes: `FeedRepository.decide()` / `undo()`, `Swipe` (Task 2).
- Produces:
  ```kotlin
  // FeedUiState.kt
  data class Ready(val jobs: List<Job>, val refreshing: Boolean = false,
      val refreshFailed: Boolean = false, val notice: Notice? = null) : FeedUiState
  /** What the snackbar says once; see the Global constraints' table. */
  enum class Notice { Liked, Passed, Gone, Refused, SaveFailed, UndoRefused, UndoFailed }
  /** [job] back at [index]; the author writes it. */
  fun List<Job>.putBack(job: Job, index: Int): List<Job>
  // FeedViewModel
  fun decide(id: Long, swipe: Swipe)
  fun undo()
  fun noticeShown(notice: Notice)   // clears it only if it is still that notice
  ```
  The ViewModel keeps the latest successful decision privately (its decision id, the
  `Job`, the row's index): `undo()` does nothing without one or while an undo runs; a
  new successful decision replaces it; a successful undo forgets it.

- [x] **Step 1 (Claude Code): `putBack()` as a `TODO()` stub, and its tests**
  (`a`, `b`, `c` made-up jobs with ids 1–3, `x` with id 9):
  - `putBackInTheMiddle`: `[a, c].putBack(b, 1) == [a, b, c]`
  - `putBackAtTheStart`: `[b, c].putBack(a, 0) == [a, b, c]`
  - `putBackPastTheEndAppends`: `[a].putBack(x, 5) == [a, x]` (the list got shorter)
  - `putBackIntoAnEmptyList`: `[].putBack(x, 3) == [x]`
  - `putBackWhenAlreadyThereChangesNothing`: `[a, x, b].putBack(x, 0) == [a, x, b]` (a
    refresh brought it back already; compare by `id`, not the whole `Job`: the refreshed
    one may have a new score)
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes `putBack()`'s body** (3–5 lines). Hints for a
  beginner: `any { it.id == job.id }` is true when some element has that id (the
  `{ … }` is a small function run for each element, `it` being the element);
  `coerceAtMost(size)` makes a number no bigger than the list's size (`7.coerceAtMost(2)
  == 2`); `toMutableList()` makes a copy you may change, `add(index, job)` inserts, and
  the copy is what you return. Kotlin's `if` gives a value, so `return if (…) this else
  …` works.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5 (Claude Code): ViewModel tests** (the fake from Task 2, a feed of `a, b,
  c`, `advanceUntilIdle()`):
  - `decideRemovesTheRowAtOnce`: `decide(2, PASS)`, before the coroutine runs: jobs
    `[a, c]`; after: notice `Passed`, the fake got `"pass"` for 2.
  - `aFailedSaveBringsTheRowBack`: `saveError = IOException()` → jobs `[a, b, c]`,
    notice `SaveFailed`, logged once.
  - `aGoneJobStaysGone`: `saveError` = HTTP 404 → jobs `[a, c]`, notice `Gone`, not
    logged. `aRefusedJobStaysGone`: HTTP 409 → `[a, c]`, `Refused`, not logged.
  - `aRefreshDuringTheSaveDoesntBringItBack` (Review focus 3): make the fake's
    `decide()` wait (a `CompletableDeferred` it awaits), `decide(2, LIKE)`, `refresh()`
    (the feed still has b), finish the refresh, release the save → `[a, c]`, `Liked`.
  - `undoPutsTheRowBack`: decide 2, then `undo()` → `[a, b, c]`, the fake got the
    decision id, notice `null`; a second `undo()` sends nothing.
  - `undoRefusedSaysSo`: HTTP 409 → `UndoRefused`, row stays gone; `IOException` →
    `UndoFailed`.
  - `undoWithoutADecisionDoesNothing`.
  - `noticeShownClearsOnlyThatNotice`: notice `Passed`, `noticeShown(Gone)` → still
    `Passed`; `noticeShown(Passed)` → `null`.
- [x] **Step 6:** FAIL; **Step 7 (Claude Code):** the ViewModel. `decide()`: take the
  row's index (none: the job isn't in the list, so nothing to put back later), remove
  it, launch the save. Success: remove the id again (Review focus 3), remember it,
  `Liked`/`Passed`. Failure: by the table; only "else" puts it back (`putBack()`) and
  logs. `HttpException.code()` decides 404 / 409. `decide()` and `undo()` do nothing
  unless the state is `Ready` (the detail is only reachable from a `Ready` Feed). PASS.
- [x] **Step 8:** the checks; commit `feat: optimistic decisions and putBack() (written by
  the author)`.

### Task 4 (app): the buttons, the snackbar, on the phone

New ideas: a `SnackbarHost` and its `SnackbarHostState` (≈ a toast queue you own);
`LaunchedEffect(key)` (runs a coroutine when `key` changes; the snackbar waits inside
it); a ViewModel shared by two screens through a wider scope; `bottomBar` in a
`Scaffold`.

**Files (app repo):**
- Modify: `…/navigation/Keys.kt`, `…/navigation/AppNav.kt`,
  `…/ui/detail/JobDetailScreen.kt`, `…/ui/detail/JobDetailRoute.kt`,
  `…/ui/feed/FeedScreen.kt`, `…/ui/feed/FeedRoute.kt`, `app/src/main/res/values/strings.xml`
- Test: `app/src/test/…/navigation/KeysTest.kt`, `…/ui/feed/FeedMessageTest.kt`

**Interfaces:**
- Consumes: `FeedViewModel.decide()` / `undo()` / `noticeShown()`, `Notice` (Task 3).
- Produces: `fun MutableList<NavKey>.closeJob(key: JobKey): Boolean` (true when it
  removed the key); `@StringRes fun noticeRes(notice: Notice): Int` (beside `messageRes`);
  `JobDetailScreen(state, onBack, onRetry, onDecide: (Swipe) -> Unit, modifier)`,
  `JobDetailRoute(viewModel, onBack, onDecide: (Swipe) -> Unit)`; `FeedScreen(…, onUndo:
  () -> Unit, onNoticeShown: (Notice) -> Unit, …)`, `FeedRoute` passing the ViewModel's.

- [x] **Step 1 (Claude Code): `closeJob()` returns a Boolean;** `KeysTest`: on `[FeedKey,
  JobKey(7)]` the first `closeJob(JobKey(7))` → `true`, the second → `false` (Review
  focus 2). `FeedMessageTest`: `noticeRes()` gives a different string for each `Notice`.
  FAIL, write, PASS.
- [x] **Step 2 (Claude Code): the detail's buttons.** A `bottomBar` with two buttons side
  by side, equal width: an outlined `detail_pass` and a filled `detail_like`; only when
  the state is `Ready` (no deciding a job that didn't load). Previews: Ready (now with
  the bar), Dark, fontScale 2.
- [x] **Step 3 (Claude Code): the snackbar on the Feed.** `FeedScreen` puts a
  `SnackbarHost` at the bottom of its box, above the system bar (`contentPadding`'s
  bottom). `FeedRoute`: `val snackbar = remember { SnackbarHostState() }`;
  `LaunchedEffect(notice)` shows `noticeRes(notice)` (with `notice_undo` and `Long` for
  `Liked`/`Passed`), calls `onUndo()` on `SnackbarResult.ActionPerformed`, then
  `onNoticeShown(notice)`.
- [x] **Step 4 (Claude Code): `AppNav`.** The `FeedViewModel` line moves above
  `NavDisplay` (the Activity's scope; a comment says why); `entry<FeedKey>` uses it.
  `entry<JobKey>`: `onDecide = { swipe -> if (backStack.closeJob(key))
  feed.decide(key.id, swipe) }`.
- [x] **Step 5:** the checks.
- [x] **Step 6 (Android Studio, phone over USB, Tailscale on): Run ▶.** These are real
  decisions (decision 8): undo each one, or `job-finder swipes --clear` on the Asus
  afterwards. Check:
  1. Open a job, "Not for me": back on the Feed, the row is gone, "Passed." with Undo.
  2. Undo: the row is back at the same place; the web app's Feed has it too.
  3. Open a job, "Interested", don't undo: the web app's Saved tab has it. Then undo it
     in the app before the snackbar goes.
  4. Tap "Interested" twice fast: one decision, the snackbar says "Saved as Interested."
     (Review focus 2). Undo.
  5. Open a job (Tailscale on), then turn Tailscale off while on the detail, "Not for
     me": the row comes back, "Couldn't save. Is Tailscale on?" (Review focus 4).
  6. Decide, turn the phone while the snackbar shows: the Feed stays without the row,
     and Undo still works.
- [x] **Step 7:** the checks; `git grep -n "ts\.net"`; commit `feat: Interested / Pass
  with Undo`, push.

### Task 5: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its rollback
  target); in `docs/plan-android-app.md` mark step 6 done; add `putBack()` to "Written by
  me" in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 6 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Deploy (Task 1 Step 5): 2026-10-26, web-only, `5c3f100`; 988 tests passed on the Asus;
  `job-finder-web` active after the restart. Rollback target: `93edf8d`. Step 6's curl
  (WSL): `404 {"detail":"This job is no longer listed"}`. The deploy was done after
  Task 3, not before Task 2 (the app's tests never touch the server).
- Phone check (Task 4 Step 6): 2026-10-26, over USB: checks 1–6 pass. The author's word:
  the swipe cards (step 9) are "the main thing".
- Other findings:
  - Task 2: the Undo header test was seen failing without `@Headers` (Review focus 1 is
    real: Retrofit sends no Content-Type on a POST with no body).
  - Task 3: the author asked Claude to write `putBack()`, so it is not in "Written by me".
    Added: a refresh keeps a notice not shown yet (else a pull to refresh closed the Undo
    snackbar), with `aRefreshKeepsTheNotice`; an Undo refused with 409 forgets the
    decision. The decision tests are in `FeedDecisionsTest.kt`.
  - Task 4: the snackbar's `LaunchedEffect` lives in `FeedScreen` (its `SnackbarHost` is
    there; previews keep working); `offersUndo()` beside `noticeRes()`.
  - Final review (a fresh reviewer): two important findings, fixed in `2963740`: (1) an
    Undo that finished after a newer decision was saved cleared that one, so it could no
    longer be undone; (2) the plan's "the detail is only reachable from a Ready Feed" is
    false after Android restarts the app on a detail: a decision then closed the detail
    and was dropped silently. Now the decision bar shows only while the Feed is `Ready`
    (`canDecide()`). Minors left for later: the old notice shows again after visiting a
    detail; two decisions answered out of order can point Undo at the older one (keep the
    higher id); the same notice twice shows one snackbar; `rememberUpdatedState` for the
    effect's callbacks; check the decision bar at fontScale 2; a test that a second Undo
    after a 409 sends nothing; the two server routes share a name.
  - App commits `24e9911`..`2963740`; 94 unit tests. Server commit `5c3f100`.
