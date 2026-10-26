# Android step 5: tap a row for the job's detail — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** tapping a Feed row opens the job's detail (the web app's detail view: score
line, facts, salary, key tasks, requirements, "Why this score", a link to the ad); Back
returns to the Feed where it was. The server gains `GET /api/jobs/{id}`, deployed first.

**Architecture:** server: `job_out()` in `web/api.py` builds a `JobOut` from
`card_info()` + `detail_info()` (the texts the web's detail view shows), and the route
ranks the one job with `active_job()`, as `POST /decisions` does. App: Navigation 3. The
back stack is a list of keys (`FeedKey`, `JobKey(id)`) that the app owns; `NavDisplay`
shows the top one and pops it on Back. Each entry gets its own ViewModels (the
ViewModel-store decorator), so the detail has a `JobDetailViewModel(id)` like step 4's
`FeedViewModel` (one `StateFlow`, a sealed state). Wiring stays manual (step 8 is Hilt).

**Tech stack:** new (Google Maven, checked 2026-10-26): `androidx.navigation3:navigation3-runtime`
and `navigation3-ui` **1.2.0** (stable; 1.3.0 is alpha), and
`androidx.lifecycle:lifecycle-viewmodel-navigation3` **2.11.0** (`version.ref =
"lifecycleRuntimeKtx"`, like step 4's two). The kotlinx.serialization plugin is already
applied (keys are `@Serializable`). If a Navigation 3 name below differs in 1.2.0, the
compiler and the 1.2.0 release notes win; note it in the Log.

**Spec:** `docs/plan-android-app.md`, step 5 row ("Navigation 3: routes, the back stack,
passing an id"), decision 6 (the API's shape: display texts from the server).

## Global constraints

- `GET /api/jobs/{posting_id}` answers `JobOut` (below) for a job **in the feed now**
  (`active_job()`, not hidden); else 404 with `{"detail": t("error.job_gone")}`. A job
  already decided still answers (step 7's Saved list will open details too). A non-number
  id is FastAPI's 422. Same login check as every route.
- `JobOut`'s fields, decided here (`snake_case`; texts from `display.py`, English):
  ```python
  class FactOut(BaseModel):  text: str; warn: bool
  class RequirementOut(BaseModel):  label: str; text: str
  class ReasonOut(BaseModel):  text: str; weight: str; sign: Sign  # "+3" / "−2" / "Hides"
  class JobOut(BaseModel):
      posting_id: int; title: str; company: str | None
      score: int; score_label: str            # "Match score, posted 2 days ago"
      facts: list[FactOut]                    # card_info().facts, without the icons
      salary: list[str]                       # the salary block's lines, see below
      key_tasks: list[str]                    # [] before the AI read
      requirements: list[RequirementOut]
      reasons: list[ReasonOut]
      url: str; site: str                     # "profession.hu"
  ```
  `salary`: as the web's `salary_block`: no amount → `[basis]`; else the figure line
  `amount` + `" " + unit` (if any) + `" · " + per_hour` (if any) + `" " + estimate` (if
  any), then `basis` if not empty. `Sign` is `display.Sign`.
- The app's keys: `@Serializable data object FeedKey : NavKey`,
  `@Serializable data class JobKey(val id: Long) : NavKey`. Only the id travels, never
  the job: the detail loads its own (Google's advice; the key must stay small and
  saveable).
- App texts (`strings.xml`): `detail_loading` "Loading the job…"; `detail_error`
  "Couldn't load this job. Is Tailscale on?"; `detail_gone` "This job is no longer in
  the feed."; `detail_retry` "Try again"; `detail_back` "Back"; `detail_open_ad` "Open on
  %1$s"; `detail_key_tasks` "Key tasks"; `detail_not_read` "Ad not read yet: only the
  card's facts are shown."; `detail_requirements` "Requirements"; `detail_why` "Why this
  score"; `detail_no_reasons` "No matching preferences"; `detail_total` "Score" (the
  web's words).
- As in step 4: ViewModels hold no Android texts and don't call `Log` (a `logError`
  function instead); only `IOException`, `HttpException`, `SerializationException` are
  caught. App tests use made-up jobs ("Minta Kft."), never the server; `git grep -n
  "ts\.net"` shows only `<tailnet>`.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks for the server and docs.

## Review focus

1. **Back loses the Feed** (it reloads with "Loading jobs…", or jumps to the top). →
   Task 4: the Feed's ViewModel lives in the `FeedKey` entry (never popped) and the
   saveable-state decorator keeps the list's scroll; phone check: scroll, open, Back.
2. **A turn of the phone on the detail** goes back to the Feed or reloads the job. →
   `rememberNavBackStack` (keys `@Serializable`) and the ViewModel-store decorator; phone
   check: turn the phone on the detail.
3. **A job that left the feed** (decided on the web, or today's run closed it) shows the
   generic "Couldn't load" and a pointless retry. → Task 1: 404; Task 3: `problemOf()`
   maps 404 to `Gone`, which shows no retry button.
4. **A double tap opens the detail twice**, so Back must be pressed twice. → Task 4:
   `openJob()` pushes only when the top isn't already a `JobKey`; unit-tested.
5. **Long texts cut off** (a long title, many requirements, big font). → the detail is a
   `LazyColumn`, no `maxLines`; a fontScale 2 preview with a long made-up job.

---

### Task 1 (server): `GET /api/jobs/{posting_id}`, deployed

**Files:**
- Modify: `src/job_finder/web/api.py`, `src/job_finder/web/app.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Produces: `FactOut`, `RequirementOut`, `ReasonOut`, `JobOut` (Global constraints);
  `def job_out(job: FeedJob) -> JobOut` in `api.py`; the route
  `@app.get("/api/jobs/{posting_id}") def api_job(posting_id: int) -> JobOut`.

- [x] **Step 1 (Claude Code): tests.** `job_out()` with `jobs_of()`:
  - `test_job_out_has_the_detail_fields`: a job with company "Minta Kft." and salary
    "Br. 650e Ft havi bér" → `title`, `company`, `score == 0`, `url`, `site` as given,
    `salary == ["650 000 Ft", t("salary.basis.gross_month")]`, `key_tasks == []`,
    `reasons == []`; `facts` texts equal `card_info(job).facts` texts.
  - `test_job_out_no_salary_is_one_line`: `salary == [t("salary.not_posted")]`.
  - `test_job_out_reasons_are_signed`: with `SHIFTS`, "Night shift" →
    `reasons == [ReasonOut(text=…, weight="−3", sign="down")]`, `score == -3`.

  Through `TestClient` (the `client` fixture):
  - `test_api_job_needs_the_login`: no header → 403.
  - `test_api_job_is_the_feeds_job`: take the first id from `/api/feed`; `/api/jobs/{id}`
    → 200, same `title` and `score` as that row.
  - `test_api_job_hidden_or_unknown_is_404`: the hidden "Senior Linux mérnök" (its id
    from the DB) and `999999` → 404, `"detail"` in the body.
  - `test_api_job_bad_id_is_422`: `/api/jobs/abc` → 422.
- [x] **Step 2:** FAIL (`ImportError`, then 404s).
- [x] **Step 3 (Claude Code): `job_out()` and the route.** The route, after `api_feed()`:
  `with reading() as conn:`, the profile and enabled prefs as `feed_now()` gets them,
  `active_job(conn, posting_id, prefs, now=…)`; `None` or `job.ranking.hidden` →
  `HTTPException(404, t("error.job_gone"))`. No profile → the same 404.
- [x] **Step 4:** PASS; the five checks; commit `feat(api): GET /api/jobs/{id}`, push.
- [x] **Step 5 (Asus): deploy**, web-only (`docs/plan-deploy-asus.md`): pull, restart
  `job-finder-web`. Claude gives the commands one at a time.
- [x] **Step 6 (phone, browser):** open `https://asus.<tailnet>.ts.net/api/jobs/<id>`
  with an id from `/api/feed`: JSON with that job; `/api/jobs/1` (long gone) → the 404.

### Task 2 (app): the detail's data — DTO, model, repository

New ideas: nested `@Serializable` classes; `@Path` in Retrofit (≈ a route parameter
`{id}` in ASP.NET); mapping a list of DTOs with `map`.

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/data/network/JobDetailDto.kt`,
  `app/src/main/java/io/github/tardosakan/jobfinder/model/JobDetail.kt`
- Modify: `…/data/network/FeedApi.kt`, `…/data/FeedRepository.kt`,
  `app/src/test/…/data/FakeFeedApi.kt`
- Test: `…/data/network/FeedApiTest.kt`, `…/data/FeedRepositoryTest.kt`

**Interfaces:**
- Produces: `JobDetailDto` (+ `FactDto`, `RequirementDto`, `ReasonDto`), field for field
  `JobOut` with `@SerialName` for `posting_id`, `score_label`, `key_tasks`;
  `@GET("api/jobs/{id}") suspend fun job(@Path("id") id: Long): JobDetailDto` on
  `FeedApi`; `data class JobDetail(id: Long, title: String, company: String?, score: Int,
  scoreLabel: String, facts: List<Fact>, salary: List<String>, keyTasks: List<String>,
  requirements: List<Requirement>, reasons: List<Reason>, url: String, site: String)`
  with `data class Fact(text: String, warn: Boolean)`,
  `data class Requirement(label: String, text: String)`,
  `data class Reason(text: String, weight: String, sign: ScoreSign)` (all in
  `model/JobDetail.kt`); `suspend fun FeedRepository.job(id: Long): JobDetail`.
  `ScoreSign` from the server's `"up"/"down"/"zero"`; anything else → `ZERO`.
- Produces (tests): `FakeFeedApi` gains `var detail: JobDetailDto` and records the asked
  ids in `val jobIds: MutableList<Long>`; its `error` applies to `job()` too.

- [x] **Step 1 (Claude Code): tests.** `FeedApiTest` (MockWebServer): a made-up `JobOut`
  JSON parses into `JobDetailDto`, the request path is `/api/jobs/42`; an unknown extra
  field is ignored. `FeedRepositoryTest`: `job(42)` maps every field (a `"down"` reason
  → `ScoreSign.DOWN`), and an `IOException` from the API reaches the caller.
- [x] **Step 2:** FAIL (doesn't compile).
- [x] **Step 3 (Claude Code): the DTOs, the model, `job()`, the mapping.**
- [x] **Step 4:** PASS; the checks; commit `feat: the job detail's data`.

### Task 3 (app): `JobDetailViewModel` and `problemOf()` — your function

New ideas: a ViewModel that gets an argument (the id) through its factory; reusing step
4's pattern on a second screen; reading an HTTP status from an exception
(`HttpException.code()`).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/ui/detail/JobDetailUiState.kt`,
  `…/ui/detail/JobDetailViewModel.kt`
- Test: `app/src/test/…/ui/detail/JobDetailUiStateTest.kt`,
  `app/src/test/…/ui/detail/JobDetailViewModelTest.kt`

**Interfaces:**
- Consumes: `FeedRepository.job()` (Task 2), `MainDispatcherRule` (step 4).
- Produces:
  ```kotlin
  sealed interface JobDetailUiState {
      data object Loading : JobDetailUiState
      data class Ready(val job: JobDetail) : JobDetailUiState
      data class Error(val problem: DetailProblem) : JobDetailUiState
  }
  enum class DetailProblem { Gone, LoadFailed }
  fun problemOf(e: Exception): DetailProblem  // the author writes it
  class JobDetailViewModel(private val id: Long, private val repository: FeedRepository?,
      private val logError: (Exception) -> Unit = {}) : ViewModel()
  ```
  with `val uiState: StateFlow<JobDetailUiState>`, `fun retry()`, the load in `init`,
  and `companion object { fun factory(id: Long, repository: FeedRepository?, logError:
  (Exception) -> Unit): ViewModelProvider.Factory }`. `repository == null` →
  `Error(LoadFailed)`, nothing loaded.

- [x] **Step 1 (Claude Code): the state file with a `TODO()` stub for `problemOf()`, and
  its tests:** `problemOf(IOException()) == LoadFailed`; an `HttpException` 404
  (`Response.error(404, "".toResponseBody())`) → `Gone`; a 500 → `LoadFailed`; a 403 →
  `LoadFailed`; a `SerializationException("x")` → `LoadFailed`.
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes `problemOf()`'s body** (3–5 lines). Hints for a
  beginner: a `when` with no value in brackets (`when { … }`) checks each condition in
  turn; `e is HttpException && e.code() == 404` is one condition, and after `e is
  HttpException` Kotlin lets you call `e.code()`; `else ->` catches the rest.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5 (Claude Code): ViewModel tests** (with `advanceUntilIdle()`):
  `loadsTheJobById` (`Loading`, then `Ready`; the fake was asked for that id);
  `aMissingJobIsGone` (fake throws a 404 → `Error(Gone)`, `logError` not called: a gone
  job is no fault); `aFailedLoadIsAnErrorAndLogged` (`IOException` → `Error(LoadFailed)`,
  logged); `retryLoadsAgain` (error, then the fake answers, `retry()` → `Loading` →
  `Ready`); `retryWhileLoadingIsIgnored` (asked once); `noServerIsLoadFailed`.
- [x] **Step 6:** FAIL; **Step 7 (Claude Code):** write the ViewModel (step 4's shape:
  keep the load's `Job`, catch only the three exceptions, `Error(problemOf(e))`, log
  unless `Gone`); PASS.
- [x] **Step 8:** the checks; commit `feat: JobDetailViewModel and problemOf() (written
  by the author)`.

### Task 4 (app): the screen and Navigation 3, on the phone

New ideas: a back stack as a list you own (push = `add`, Back = `removeLastOrNull()`;
≈ a `Stack<T>` of page models, where the framework draws the top one); keys as
`@Serializable` classes (so the stack survives a turn of the phone and Android killing
the app in the background); `entryProvider { entry<K> { key -> … } }` (which screen for
which key; ≈ a `switch` on the key's type); entry decorators (each entry keeps its own
saved state and ViewModels); `Modifier.clickable`; a `Scaffold` with a `TopAppBar`;
`LocalUriHandler` to open a link in the browser.

**Files (app repo):**
- Modify: `gradle/libs.versions.toml`, `app/build.gradle.kts` (the three libraries)
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/navigation/Keys.kt`
  (`FeedKey`, `JobKey`, `openJob()`), `…/navigation/AppNav.kt`,
  `…/ui/detail/JobDetailRoute.kt`, `…/ui/detail/JobDetailScreen.kt`
- Modify: `…/ui/feed/JobRow.kt`, `…/ui/feed/FeedScreen.kt`, `…/ui/feed/FeedRoute.kt`,
  `…/MainActivity.kt`, `app/src/main/res/values/strings.xml`, `…/data/SampleJobs.kt`
  (a made-up `JobDetail` for previews)
- Test: `app/src/test/…/navigation/KeysTest.kt`

**Interfaces:**
- Consumes: `JobDetailViewModel`, `JobDetailUiState` (Task 3); `FeedViewModel`,
  `FeedRoute` (step 4).
- Produces: `fun MutableList<NavKey>.openJob(id: Long)` (adds `JobKey(id)` unless the
  last key is already a `JobKey`); `@Composable fun AppNav(repository: FeedRepository?,
  header: String, contentPadding: PaddingValues, logError: (String, Exception) -> Unit)`;
  `JobRow(job, onClick: () -> Unit, modifier)`; `FeedScreen(…, onJobClick: (Long) ->
  Unit, …)` and `FeedRoute(…, onJobClick)`; `@Composable fun JobDetailScreen(state:
  JobDetailUiState, onBack: () -> Unit, onRetry: () -> Unit, modifier: Modifier =
  Modifier)`; `@Composable fun JobDetailRoute(viewModel: JobDetailViewModel, onBack: ()
  -> Unit)`.

- [x] **Step 1 (Claude Code): the libraries;** `assembleDebug` still passes.
- [x] **Step 2 (Claude Code): `Keys.kt` and its tests:** `openJob(7)` on `[FeedKey]` →
  `[FeedKey, JobKey(7)]`; again `openJob(8)` → unchanged (Review focus 4). FAIL, then
  write it, PASS.
- [x] **Step 3 (Claude Code): `JobDetailScreen`.** A `Scaffold` whose `TopAppBar` has a
  back arrow (`detail_back`), the site as title when `Ready`, an open-in-browser action.
  `Loading` → the spinner and `detail_loading`; `Error(Gone)` → `detail_gone`;
  `Error(LoadFailed)` → `detail_error` and a `detail_retry` button. `Ready` → a
  `LazyColumn`: the signed score (`signed()`, `scoreColor`) and `scoreLabel`; title;
  company; the facts (a warn fact in the error colour); the salary lines; "Key tasks"
  (or `detail_not_read`); "Requirements" (label above text); "Why this score" (each
  reason with its weight in its sign's colour, or `detail_no_reasons`, then
  `detail_total` with the score); an outlined button `detail_open_ad` with the site. Both
  ad links use `LocalUriHandler.current.openUri(job.url)`. No `maxLines` anywhere.
  Make `scoreColor` internal so both screens share it. Previews: Ready, Dark, Not read
  (no key tasks, no reasons), Loading, Gone, Error, Long + fontScale 2 (Review focus 5).
- [x] **Step 4 (Claude Code): rows you can tap.** `JobRow` gets `onClick` (a
  `clickable` before the padding, so the whole row reacts); `FeedScreen`/`FeedRoute` pass
  `onJobClick(job.id)` down.
- [x] **Step 5 (Claude Code): `AppNav` and `MainActivity`.** `AppNav`:
  `val backStack = rememberNavBackStack(FeedKey)`; `NavDisplay(backStack, onBack = {
  backStack.removeLastOrNull() }, entryDecorators =
  listOf(rememberSaveableStateHolderNavEntryDecorator(),
  rememberViewModelStoreNavEntryDecorator()), entryProvider = entryProvider { … })`.
  `entry<FeedKey>`: step 4's `viewModel(factory = FeedViewModel.factory(…))` moves here
  from `MainActivity`, then `FeedRoute(…, onJobClick = { backStack.openJob(it) })`.
  `entry<JobKey> { key -> }`: `viewModel(factory = JobDetailViewModel.factory(key.id,
  repository) { logError("Couldn't load job ${key.id}", it) })`, then
  `JobDetailRoute(…, onBack = { backStack.removeLastOrNull() })`. The detail keeps the
  `Scaffold`'s padding through its own `Scaffold`; `MainActivity` keeps building the
  repository and calls `AppNav(…)` with `Log.w(TAG, msg, e)` as `logError`.
- [x] **Step 6:** the checks.
- [x] **Step 7 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. Tap a row: the detail opens with the same title and score as the row.
  2. "Open on …" and the top-right icon open the ad in the browser; come back to the app.
  3. Back (gesture and the arrow): the Feed, at the same scroll spot, no "Loading jobs…"
     (Review focus 1).
  4. On the detail, turn the phone: still the detail, no reload (Review focus 2).
  5. Tap a row twice fast, then Back once: the Feed (Review focus 4).
  6. Tailscale off, open a job: the error with "Try again"; Tailscale on, Try again: the
     job.
  7. Optional: a job gone since the feed loaded (decide it on the web app, then tap it in
     the app without refreshing): "no longer in the feed", no retry (Review focus 3).
- [x] **Step 8:** the checks; `git grep -n "ts\.net"`; commit `feat: the job detail with
  Navigation 3`, push.

### Task 5: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its rollback
  target); in `docs/plan-android-app.md` mark step 5 done; add `problemOf()` to "Written
  by me" in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 5 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Deploy (Task 1 Step 5): 2026-10-26, web-only, `385d2c4`; 982 tests passed on the Asus;
  `job-finder-web` active after the restart. Rollback target: `ff0789a`. Phone browser:
  `/api/jobs/{id}` gives the job's JSON, `/api/jobs/1` the 404.
- Phone check (Task 4 Step 7): 2026-10-26, over USB: checks 1–6 pass (the detail opens,
  the ad opens in the browser, Back returns to the same Feed spot both ways, turning the
  phone keeps the detail, a fast double tap needs one Back, Tailscale off shows the error
  and Try again loads). Check 7 skipped; it can't work as written anyway: a decided job
  still answers 200. The 404 comes from a hidden job or one unseen for 7 days.
- Other findings:
  - Task 1: the thousands in salaries use a no-break space (`650\u00a0000`); the test's
    string was corrected.
  - Task 3: the author asked Claude to write `problemOf()`, so it is not in "Written by me".
  - Task 4: in 1.2.0, `rememberSaveableStateHolderNavEntryDecorator` is in
    `androidx.navigation3.runtime`. The two icons are vector drawables (Material 3 no
    longer brings the icon library). The top-bar ad icon was removed by the author's
    choice: only the "Open on …" button stays.
  - Final review (a fresh reviewer): one important finding, fixed: two fast taps on the
    detail's ← arrow emptied the back stack and crashed the app (`closeJob()` now pops
    only its own key; the system Back was already safe). Minors left for later: "Open on
    …" crashes if no app can open the URL; a long KDoc line in `JobDetailScreen.kt`.
  - App commits `090c130`..`9216f66`; 67 unit tests. Server commit `385d2c4`.
