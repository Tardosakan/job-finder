# Android step 7: Saved and Mark applied — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app gets a bottom bar with two tabs, Feed and Saved. Saved lists the jobs
marked Interested, newest first, as the web's Saved tab: the score swiped on, the title,
"company · Saved 21 Oct", and a stage line ("Applied 21 Oct", "Ad closed", or a "Mark
applied" button). A tap on a row opens the ad in the browser. The server gains `GET
/api/saved` and `POST /api/decisions/{id}/applied`, deployed first.

**Architecture:** server: `saved()`'s query and `display.saved_row()` already make each
row's texts; `api.py` gets `SavedOut` / `saved_out()` and an `AppliedOut` that also carries
the display text ("Applied 26 Oct"), so the app formats no date; the applied route gets a
second path under `/api/` as in step 6. App: a second list with its own `SavedViewModel`,
made per visit (the Saved entry's ViewModel store), so each visit loads fresh and a job
liked in the Feed is there. Mark applied is **not** optimistic, unlike step 6: the button
is disabled while the save runs (`marking`), and the row changes only when the server
answers with the date: a second pattern beside step 6's. The score text moves out of
`JobRow` into a `ScoreText` both rows use (reusing components). Tabs on one back stack:
the Feed stays at the bottom, Saved goes on top of it, so Back on Saved returns to the
Feed (Android's rule: Back from a tab goes to the start tab, then leaves the app).

**Tech stack:** no new libraries. Material 3's `NavigationBar` / `NavigationBarItem`;
`LocalUriHandler` (opens a link outside the app); `pluralStringResource` ("1 job" / "3
jobs"); two vector drawables made in Android Studio (Vector Asset).

**Spec:** `docs/plan-android-app.md`, step 7 row ("A second list with its own ViewModel;
reusing components"), decision 6 (the API's shape: display texts from the server), decision
8 (Mark applied on the live Asus is real; a test mark is cleared by hand, see Task 4).

## Global constraints

- `GET /api/saved` answers `SavedOut {jobs: list[SavedRowOut]}`, newest decision first,
  likes only, closed ads included (as `/saved`). `SavedRowOut`: `decision_id: int`,
  `posting_id: int`, `title: str`, `meta: str` ("Minta Kft. · Saved 21 Oct"), `score: int`
  (the snapshot swiped on), `stage: "applied" | "closed" | "open"`, `applied: str | None`
  ("Applied 21 Oct"), `url: str`. No profile yet: `{"jobs": []}`.
- `POST /api/decisions/{decision_id}/applied` (and the PWA's `/decisions/{id}/applied`, one
  handler) answers `AppliedOut {decision_id: int, applied_at: str, applied: str}`; a second
  tap keeps the first date. Errors as today: 404 no such saved job, 409 not a like, 415
  not JSON, 403 no login or cross-site. The PWA ignores the new `applied` field.
- The app's `Stage`: `enum class Stage { OPEN, CLOSED, APPLIED }`; on the wire `"open"` /
  `"closed"` / `"applied"`, mapped in the repository; anything else → `CLOSED` (no button
  for a stage the app doesn't know).
- What Mark applied does:
  | Server answer | Row | Notice |
  |---|---|---|
  | 200 | stage `APPLIED`, `applied` = the answer's text | none |
  | 404 / 409 (undone in the Feed meanwhile) | removed | `NotSaved` |
  | anything else (`IOException`, 5xx, bad JSON) | unchanged, button back | `MarkFailed` |
- App texts (`strings.xml`), the web's words where it has them: `tab_feed` "Feed";
  `tab_saved` "Saved"; `saved_title` "Saved"; plurals `saved_count` one "%d job", other
  "%d jobs"; `saved_loading` "Loading saved jobs…"; `saved_empty_title` "Nothing saved
  yet"; `saved_empty` "Jobs you mark Interested appear here."; `saved_mark_applied` "Mark
  applied"; `saved_closed` "Ad closed"; `notice_not_saved` "This job is no longer saved.";
  `MarkFailed` reuses `notice_save_failed`; errors reuse `feed_error`,
  `feed_refresh_error`, `feed_no_server`.
- As in steps 4–6: ViewModels hold no Android texts and don't call `Log` (`logError`); only
  `IOException`, `HttpException`, `SerializationException` are caught; a 404 or 409 is no
  fault and isn't logged. App tests use made-up jobs, never the server.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the server and docs.

## Review focus

1. **Back on Saved leaves the app** (or a tab tap stacks Saved twice, so Back needs two
   taps). → Task 4: `openTab()`'s tests; phone check 2.
2. **A double tap on "Mark applied"** sends two POSTs. → Task 3: `markApplied()` does
   nothing while that row is in `marking`; the button is disabled meanwhile.
3. **Undone in the Feed, still on Saved** (the Feed's Undo, then Saved shown from before):
   Mark applied answers 404 → the row goes with "This job is no longer saved.", not
   "Couldn't save". → Task 3's tests.
4. **A refresh while a mark runs**: the answer must land on the refreshed list (by
   decision id), not bring back an old list. → Task 3: `aRefreshDuringTheMarkKeepsIt`.
5. **A link the phone can't open** (no browser, a bad URL) must not crash the app. →
   Task 4: `openUri` inside a `try`, `IllegalArgumentException` caught (Compose's
   `UriHandler` throws it); phone check 3 covers the normal case.

---

### Task 1 (server): `/api/saved` and `/api/decisions/{id}/applied`, deployed

**Files:**
- Modify: `src/job_finder/web/api.py`, `src/job_finder/web/app.py`
- Test: `tests/test_api.py`, `tests/test_web.py` (`test_mark_applied_sets_date`'s exact
  JSON gains `applied`)

**Interfaces:**
- Produces in `api.py`: `class SavedRowOut(BaseModel)` and `class SavedOut(BaseModel)` as
  in the Global constraints; `def saved_out(rows: Sequence[sqlite3.Row]) -> SavedOut`
  (rows: `db.decisions.saved_jobs()`; texts and stage from `display.saved_row()`);
  `class AppliedOut(BaseModel): decision_id: int; applied_at: str; applied: str`, the text
  being `t("saved.applied_on", date=short_date(applied_at))`.
- In `app.py`: `@app.get("/api/saved") def api_saved() -> SavedOut`; `applied()` gains
  `@app.post("/api/decisions/{decision_id}/applied")` and returns `AppliedOut`.

- [x] **Step 1 (Claude Code): tests** in `test_api.py` (the `client` fixture; `api_decide`
  from step 6 to like jobs):
  - `test_api_saved_needs_the_login`: no header → 403.
  - `test_api_saved_is_empty_at_first`: → 200, `{"jobs": []}`.
  - `test_api_saved_rows_have_exactly_the_apps_fields`: like one job → its row's keys are
    exactly the eight fields; `stage == "open"`, `applied is None`, `score` an int,
    `meta` ends with `"Saved <short_date(today)>"`.
  - `test_api_saved_is_likes_newest_first`: like A, pass B, like C → titles `[C, A]`.
  - `test_api_saved_stages`: as `test_web.py`'s `test_saved_stage_lines` (applied,
    closed, applied-then-closed, open), checking `stage` and `applied`.
  - `test_api_applied_answers_the_text`: like, then `POST
    /api/decisions/{id}/applied` with `Content-Type: application/json` and no body → 200,
    keys `decision_id`, `applied_at`, `applied`; `applied == "Applied " +
    short_date(today)`; `/api/saved` now shows `stage == "applied"`.
  - `test_api_applied_twice_keeps_the_first_date`, `test_api_applied_unknown_is_404`
    (decision `999999`), `test_api_applied_on_a_pass_is_409`.
- [x] **Step 2:** FAIL (404s on the new paths).
- [x] **Step 3 (Claude Code): the models, `saved_out()`, the route and the second
  decorator.** `test_web.py`'s Saved tests stay green; `test_mark_applied_sets_date`
  expects the extra `applied` key.
- [x] **Step 4:** PASS; the five checks; commit `feat(api): GET /api/saved and Mark
  applied`, push.
- [x] **Step 5 (Asus): deploy**, web-only (`docs/plan-deploy-asus.md`): pull, restart
  `job-finder-web`. Claude gives the commands one at a time. Rollback target: the commit
  before Task 1.
- [x] **Step 6 (WSL, dev PC on the tailnet): a harmless try.** `curl -s
  https://asus.<tailnet>.ts.net/api/saved` → the Saved tab's jobs as JSON (read only).

### Task 2 (app): Saved over the wire — model, DTOs, API, repository

New ideas: a second model with an `enum` read from a string (and what to do with one the
app doesn't know); a nullable field in JSON (`String?` ↔ `null`).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/model/SavedJob.kt`,
  `…/data/network/SavedDto.kt`
- Modify: `…/data/network/FeedApi.kt`, `…/data/FeedRepository.kt`,
  `app/src/test/…/data/FakeFeedApi.kt`
- Test: `…/data/network/FeedApiTest.kt`, `…/data/FeedRepositoryTest.kt`

**Interfaces:**
- Produces: `enum class Stage { OPEN, CLOSED, APPLIED }` and `data class SavedJob(val
  decisionId: Long, val postingId: Long, val title: String, val meta: String, val score:
  Int, val stage: Stage, val applied: String?, val url: String)` in `model/SavedJob.kt`;
  `@Serializable SavedDto(val jobs: List<SavedRowDto>)`, `SavedRowDto` (the server's eight
  fields, `@SerialName` for the snake_case ones), `AppliedDto(@SerialName("decision_id")
  decisionId: Long, @SerialName("applied_at") appliedAt: String, val applied: String)`;
  on `FeedApi`: `@GET("api/saved") suspend fun saved(): SavedDto` and
  `@Headers("Content-Type: application/json") @POST("api/decisions/{id}/applied") suspend
  fun applied(@Path("id") decisionId: Long): AppliedDto`; on `FeedRepository`: `suspend
  fun saved(): List<SavedJob>` and `suspend fun markApplied(decisionId: Long): String`
  (the "Applied 26 Oct" text); `fun SavedRowDto.toSavedJob(): SavedJob` beside `toJob()`.
- Produces (tests): `FakeFeedApi` gains `var saved: SavedDto? = null` (`saved()` throws
  `error` like `feed()`), `var appliedText: String = "Applied 26 Oct"`, `var markError:
  Exception? = null`, `var markGate: CompletableDeferred<Unit>? = null`, and records `val
  marked: MutableList<Long>`.

- [x] **Step 1 (Claude Code): tests.** `FeedApiTest` (MockWebServer): `parsesSaved` (a
  row with `applied: null` and one with a text; path `/api/saved`);
  `markAppliedSendsJsonWithNoBody` (path `/api/decisions/7/applied`, POST, `Content-Type`
  starts with `application/json`, body size 0; the answer's `applied` comes back).
  `FeedRepositoryTest`: `"open"` / `"closed"` / `"applied"` map to their `Stage`, `"later"`
  → `CLOSED`; `markApplied(7)` returns the fake's text and the fake got 7.
- [x] **Step 2:** FAIL (doesn't compile).
- [x] **Step 3 (Claude Code): the model, the DTOs, the API, the repository.**
- [x] **Step 4:** PASS; the checks; commit `feat: reading Saved and marking applied`.

### Task 3 (app): `SavedViewModel` and `markedApplied()` (your function)

New ideas: a second ViewModel next to the first (the same shape, its own state); a
pending set (`marking`) instead of an optimistic change; `map` and `copy` to change one
element of a read-only list.

**Files (app repo):**
- Create: `…/ui/saved/SavedUiState.kt`, `…/ui/saved/SavedViewModel.kt`
- Test: `app/src/test/…/ui/saved/MarkedAppliedTest.kt`, `…/ui/saved/SavedViewModelTest.kt`

**Interfaces:**
- Consumes: `FeedRepository.saved()` / `markApplied()`, `SavedJob`, `Stage` (Task 2);
  `Problem` from `ui/feed` (reused as it is).
- Produces:
  ```kotlin
  // SavedUiState.kt
  sealed interface SavedUiState {
      data object Loading : SavedUiState
      data class Ready(val jobs: List<SavedJob>, val refreshing: Boolean = false,
          val refreshFailed: Boolean = false, val marking: Set<Long> = emptySet(),
          val notice: SavedNotice? = null) : SavedUiState   // marking: decision ids
      data class Error(val problem: Problem) : SavedUiState
  }
  enum class SavedNotice { NotSaved, MarkFailed }
  /** The row with [decisionId] as applied, [applied] its text; the author writes it. */
  fun List<SavedJob>.markedApplied(decisionId: Long, applied: String): List<SavedJob>
  // SavedViewModel(repository: FeedRepository?, logError: (Exception) -> Unit = {})
  val uiState: StateFlow<SavedUiState>
  fun refresh()                         // as the Feed's; loads in init
  fun markApplied(decisionId: Long)
  fun noticeShown(notice: SavedNotice)  // clears it only if it is still that notice
  companion object { fun factory(repository, logError): ViewModelProvider.Factory }
  ```

- [x] **Step 1 (Claude Code): `markedApplied()` as a `TODO()` stub, and its tests**
  (made-up `SavedJob`s `a`, `b`, `c` with decision ids 1–3, all `OPEN`, `applied` null):
  - `marksTheOneRow`: `[a, b, c].markedApplied(2, "Applied 26 Oct")` → `b` is `APPLIED`
    with that text; `a` and `c` unchanged (`==` the old ones); same order.
  - `anUnknownIdChangesNothing`: `[a, b].markedApplied(9, …) == [a, b]` (a refresh took
    it away).
  - `anEmptyListStaysEmpty`.
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes `markedApplied()`'s body** (1–3 lines). Hints for a
  beginner: `map { … }` makes a new list, running the `{ … }` once per element (`it` is the
  element) and keeping what it gives back: `listOf(1, 2, 3).map { it * 10 } == [10, 20,
  30]`. `copy(…)` makes a new `SavedJob` with only the named fields changed:
  `a.copy(title = "X")` is `a` with another title. Kotlin's `if` gives a value, so the
  `{ … }` can be `if (it.decisionId == decisionId) it.copy(…) else it`.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5 (Claude Code): ViewModel tests** (the fake from Task 2, a Saved list of `a,
  b, c`, `advanceUntilIdle()`):
  - `loadsOnStart` (Ready with the three), `noServerIsNoServer`, `aFailedFirstLoadIsAnError`
    (logged once), `aFailedRefreshKeepsTheRows` (`refreshFailed`).
  - `markShowsPendingThenApplied`: `markApplied(2)`, before the coroutine runs:
    `marking == {2}`, `b` still `OPEN`; after: `b` `APPLIED` with the fake's text,
    `marking` empty, notice `null`.
  - `aSecondTapWhileMarkingSendsNothing` (Review focus 2): `markGate` holds the save; two
    `markApplied(2)` → the fake got 2 once.
  - `notSavedRemovesTheRow` (Review focus 3): HTTP 404 → `[a, c]`, notice `NotSaved`, not
    logged; the same for HTTP 409.
  - `aFailedMarkLeavesTheRow`: `IOException` → `b` still `OPEN`, `marking` empty, notice
    `MarkFailed`, logged once.
  - `aRefreshDuringTheMarkKeepsIt` (Review focus 4): `markGate` holds the save,
    `refresh()` with a new list `[b, c]`, release → `[b (APPLIED), c]`.
  - `noticeShownClearsOnlyThatNotice`.
- [x] **Step 6:** FAIL; **Step 7 (Claude Code):** the ViewModel, shaped as
  `FeedViewModel` (its own small started/failed states; a refresh keeps `marking` and a
  notice not shown yet). `markApplied()` does nothing unless `Ready` and not already
  marking that id. PASS.
- [x] **Step 8:** the checks; commit `feat: SavedViewModel and markedApplied() (written by
  the author)`.

### Task 4 (app): the tabs and the Saved screen, on the phone

New ideas: a bottom `NavigationBar` (≈ a tab control); tabs on one back stack; one
composable used by two screens (`ScoreText`); `LocalUriHandler` to open a link in the
browser; plurals in `strings.xml`; Android Studio's Vector Asset tool.

**Files (app repo):**
- Create: `…/ui/feed/ScoreText.kt`, `…/ui/saved/SavedRow.kt`, `…/ui/saved/SavedScreen.kt`,
  `…/ui/saved/SavedRoute.kt`, `…/navigation/TabBar.kt`,
  `app/src/main/res/drawable/ic_feed.xml`, `…/drawable/ic_saved.xml`
- Modify: `…/navigation/Keys.kt`, `…/navigation/AppNav.kt`, `…/MainActivity.kt`,
  `…/ui/feed/JobRow.kt`, `app/src/main/res/values/strings.xml`
- Test: `app/src/test/…/navigation/KeysTest.kt`, `…/ui/saved/SavedMessageTest.kt`

**Interfaces:**
- Consumes: `SavedViewModel`, `SavedUiState`, `SavedNotice` (Task 3).
- Produces: `@Serializable data object SavedKey : NavKey`; `fun
  MutableList<NavKey>.openTab(tab: NavKey)` (keeps `FeedKey` at the bottom, removes the
  rest, then adds `tab` unless it is `FeedKey`); `fun List<NavKey>.currentTab(): NavKey?`
  (the top key when it is `FeedKey` or `SavedKey`, else `null`: no bar on a detail);
  `@Composable fun ScoreText(score: Int, modifier: Modifier = Modifier)` (the text,
  colour, width and alignment `JobRow` has now); `@Composable fun TabBar(current: NavKey,
  onTab: (NavKey) -> Unit)`; `SavedScreen(state, onRefresh, onOpen: (String) -> Unit,
  onMarkApplied: (Long) -> Unit, onNoticeShown: (SavedNotice) -> Unit, modifier,
  contentPadding)`; `@StringRes fun savedMessageRes(state: SavedUiState): Int?` and
  `@StringRes fun savedNoticeRes(notice: SavedNotice): Int`.

- [x] **Step 1 (Claude Code): keys and texts, test first.** `KeysTest`: `[Feed]
  .openTab(Saved)` → `[Feed, Saved]`; again → still `[Feed, Saved]`; `[Feed, Saved]
  .openTab(Feed)` → `[Feed]`; `[Feed, JobKey(7)].currentTab()` → `null`; `[Feed,
  Saved].currentTab()` → `SavedKey` (Review focus 1). `SavedMessageTest`: Loading →
  `saved_loading`; Ready empty → `null` (the empty state is its own block); each
  `SavedNotice` → a string. FAIL, write, PASS.
- [x] **Step 2 (Android Studio, the author): two icons.** Right-click `res/drawable` →
  New → Vector Asset → Clip art: "list" saved as `ic_feed`, "bookmark" as `ic_saved`. Claude
  checks the files and the build.
- [x] **Step 3 (Claude Code): `ScoreText`** out of `JobRow` (no look changes; the Feed's
  previews still match), then the Saved screen: a header ("Saved", the count with
  `pluralStringResource`), the empty block (`saved_empty_title`, `saved_empty`), one
  `SavedRow` per job (`ScoreText`, title, meta, then the stage: `APPLIED` → its text in
  the primary colour, `CLOSED` → `saved_closed`, `OPEN` → a `TextButton`
  `saved_mark_applied`, disabled while in `marking`), pull to refresh, the snackbar as on
  the Feed (no action, `Short`). A row tap: `onOpen(job.url)`. Previews: Ready (all three
  stages), Dark, Empty, fontScale 2.
- [x] **Step 4 (Claude Code): the tabs.** `MainActivity`'s `Scaffold` moves into
  `AppNav`, with `bottomBar = { backStack.currentTab()?.let { TabBar(it) {
  backStack.openTab(it) } } }`. `entry<SavedKey>` makes its `SavedViewModel` there (the
  entry's store: a fresh load each visit) and passes `onOpen` to
  `LocalUriHandler.current.openUri`, inside a `try` that catches
  `IllegalArgumentException` (Review focus 5) and logs it through `logError`.
- [x] **Step 5:** the checks.
- [x] **Step 6 (Android Studio, phone over USB, Tailscale on): Run ▶.** Mark applied is a
  real save (decision 8); a test mark is cleared on the Asus with `sqlite3`, Claude gives
  the command. Check:
  1. The bar shows Feed and Saved; Saved lists what the web's Saved tab lists, same order,
     same stage lines; the count is right ("1 job" / "N jobs").
  2. Back on Saved goes to the Feed; Back on the Feed leaves the app. Tapping Saved twice
     needs one Back. The bar is gone on a job's detail.
  3. A row tap opens the ad in the browser; Back returns to Saved.
  4. In the Feed, "Interested" on a job, then Saved: it is at the top.
  5. Mark applied on it: "Applied 26 Oct" (today); the web's Saved tab shows the same.
  6. Tailscale off, Mark applied on another: "Couldn't save. Is Tailscale on?", the
     button is back. Tailscale on.
- [x] **Step 7:** the checks; `git grep -n "ts\.net"`; commit `feat: Saved tab with Mark
  applied`, push.

### Task 5: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its rollback
  target); in `docs/plan-android-app.md` mark step 7 done; add `markedApplied()` to
  "Written by me" in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 7 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step

- Opening a saved job's detail in the app (the web's Saved opens the ad too; the detail's
  decision buttons would be wrong there). Later, with the application screens (stage A).
- Step 6's minors (its Log), unless one bites while trying this step.

## Log (filled in while doing the step)

- Deploy (Task 1 Step 5): 2026-10-26, web-only, `ddb984a`; 997 tests passed on the Asus;
  `job-finder-web` active after the restart. Rollback target: `f1df829`. Step 6's curl
  (WSL): `GET /api/saved` → 200 with the live Saved rows. As in step 6, the deploy came
  just before the phone check (the app's tests never touch the server).
- Phone check (Task 4 Step 6): 2026-10-26, over USB: checks 1–6 pass. The author asked
  for the web's layout on the app; their choice: leave it for step 10 (its plan should
  bring the web's top bars, stage chips, colours and fonts, not only the theme).
- Other findings:
  - Task 3: the author asked Claude to write `markedApplied()`, so it is not in "Written
    by me".
  - Task 4: Claude wrote the tab icons (`ic_feed`, `ic_saved`: Material "list" and
    "bookmark") by hand, like `ic_arrow_back`, instead of the Vector Asset step.
  - Final review (a fresh reviewer): one important finding, fixed in `a32ad45`: a tap on
    a disabled "Mark applied" (a fast double tap) or on the "Applied" text it turned into
    fell through to the row and opened the ad. Now only the score, title and meta open
    the ad; checked on the phone (no automated test: Compose UI tests come in step 11).
    Minors left for later: a refresh started before a mark but answered after it can show
    "Mark applied" again (a second tap is harmless); no feedback when a link can't be
    opened; the Feed's Undo snackbar shows again after a tab trip (step 6's minor, more
    likely with tabs; Undo of an applied job then says "Only the last decision…"); the tab
    bar appears and goes at once during screen changes; a Like still saving can be missing
    from Saved until a pull to refresh; any 404 on Mark applied counts as "no longer
    saved".
  - App commits `24fcd85`..`a32ad45`; 122 unit tests. Server commit `ddb984a`.
