# Android step 3: the real Feed from the Asus — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app's list shows the real ranked jobs from the Asus instead of the made-up
ones. The server gains `GET /api/feed` (List's rows, with List's sorts), deployed first.

**Architecture:** server: Pydantic response models and one pure function in a new
`web/api.py` (`feed_out()`), and the route in `create_app` beside the pages (it needs
their `reading()` and `feed_now()`); the List page and the API share one helper for
"sort, then cap at 100", so they always show the same rows. App: the data layer arrives:
`FeedApi` (Retrofit interface) → `FeedRepository` (maps the network model `FeedRowDto`
to the app's `Job`) → `MainActivity` loads it with `produceState`. No ViewModel yet: step
4 adds it with Loading / Error states; this step shows only "loading", the list, or one
error line. Wiring is manual, in `MainActivity` (step 4 moves it, step 8 is Hilt).

**Tech stack:** server: FastAPI + Pydantic (already there). App, new (Maven Central,
2026-10-26): Retrofit 3.0.0 with its `converter-kotlinx-serialization` 3.0.0, OkHttp
5.5.1, kotlinx-serialization-json 1.12.0 (plugin `org.jetbrains.kotlin.plugin.serialization`
at the Kotlin version, 2.4.21), kotlinx-coroutines-test 1.11.0, `mockwebserver3` 5.5.1
(tests only). All versions go in `gradle/libs.versions.toml`.

**Spec:** `docs/plan-android-app.md`, step 3 row ("Coroutines, Retrofit,
kotlinx.serialization, the repository"), decisions 5–8.

## Global constraints

- Server: the web package's rules hold (`CLAUDE.md` → Rules → web app): the API sits
  behind the same login middleware; it only reads (`reading()`, `query_only`); `api.py`
  imports nothing from `enrich`, `pipeline`, `extract.ai` or adapters.
- The JSON, decided here (decision 6's details):
  ```json
  {"jobs": [{"posting_id": 12, "title": "…", "meta": "Minta Kft. · Budapest · Hybrid",
             "score": -4, "salary": "650 000 Ft gross"}],
   "capped": false, "run_in_progress": false}
  ```
  `score` is a number (the app signs it, step 2); `meta` is `RowInfo.meta` (`""` when
  empty); `salary` is `SalaryView.short`, `null` when the ad posts none (the app shows
  nothing, as in step 2). `capped`: more than 100 rows after the sort. `posting_id`
  matches the name `POST /decisions` already uses (step 6).
- `?sort=` takes List's sorts (`score`, `salary`, `newest`, `experience`; default
  `score`); an unknown value is a 422 with FastAPI's `{"detail": …}` (an API answers
  wrong input with an error, unlike the page, which falls back).
- No profile yet: `{"jobs": [], "capped": false, "run_in_progress": false}`, not an error.
- App: the server address comes from `local.properties` (`jobfinder.serverUrl=https://asus.<tailnet>.ts.net`)
  into `BuildConfig.SERVER_URL`; nothing with the real tailnet name is committed (check:
  `git grep -n "ts\.net"` shows only `<tailnet>`).
- App tests use made-up JSON (names like "Minta Kft."), never the server.
- Checks: this repo's five checks; the app's `cmd.exe /c gradlew.bat spotlessCheck
  lintDebug testDebugUnitTest assembleDebug` → `BUILD SUCCESSFUL`.

## Review focus

1. **The tailnet name leaks** into either repo (a test, a doc, `build.gradle.kts`). →
   Global constraints' `git grep` before each app commit; `local.properties` stays ignored.
2. **The base URL without a trailing slash**: Retrofit throws `IllegalArgumentException`
   at start-up ("baseUrl must end in /"); `http://` would be blocked by Android
   (cleartext) with a confusing error. → Task 3's `baseUrl()` and its tests.
3. **A cancelled load reported as an error, or swallowed**: `runCatching { }` also catches
   `CancellationException`, which breaks coroutine cancellation. → Task 6 catches only
   `IOException`, `HttpException` and `SerializationException`.
4. **Server and app disagree on the JSON** (a renamed field crashes the app, or a new one
   does): → Task 1 test pins the exact keys; the app's `Json` has
   `ignoreUnknownKeys = true` (new server fields are fine) and Task 4 parses the same
   shape, nulls included.
5. **The API shows other rows than List** (sorted after the cap, or a different cap). →
   Task 1's shared helper and a test that List's rows and the API's are the same, per sort.
6. **The API skips the login check**. → Task 2 test: no header → 403.

---

### Task 1 (server): the JSON's shape and `feed_out()`

New ideas (Python, compared to C#): a Pydantic model as a response type (≈ a C# DTO
`record` that ASP.NET serialises to JSON; FastAPI validates it on the way out too).

**Files:**
- Create: `src/job_finder/web/api.py`
- Modify: `src/job_finder/web/display.py` (add `list_rows()`), `src/job_finder/web/app.py`
  (the List page uses `list_rows()`)
- Test: `tests/test_api.py` (new), `tests/test_display.py`

**Interfaces:**
- Produces: `list_rows(jobs: Sequence[FeedJob], sort: str) -> tuple[list[FeedJob], bool]`
  in `display.py`: `sort_jobs()`, then the first `FEED_LIST` rows, and whether it capped.
  `FEED_LIST` moves from `app.py` to `display.py`.
- Produces in `api.py`: `class FeedRowOut(BaseModel)` (`posting_id: int`, `title: str`,
  `meta: str`, `score: int`, `salary: str | None`), `class FeedOut(BaseModel)`
  (`jobs: list[FeedRowOut]`, `capped: bool`, `run_in_progress: bool`),
  `Sort = Literal["score", "salary", "newest", "experience"]`,
  `feed_out(result: FeedResult | None, prefs: Sequence[Preference], sort: Sort) -> FeedOut`.

- [x] **Step 1 (Claude Code): tests.** `test_display.py`: `list_rows` keeps the sort's
  order, caps at `FEED_LIST` with `True`, under it `False`. `test_api.py` (built on the
  `test_web.py` helpers, made-up cards from `factories`): `feed_out(None, [], "score")` is
  empty; a row's keys are exactly the five above; a negative score stays a number; a
  job with no salary has `salary is None`; the order follows `sort`; `Sort`'s values ==
  `display.SORTS` (so the two can't drift).
- [x] **Step 2:** run them: FAIL (no `api.py`, no `list_rows`).
- [x] **Step 3 (Claude Code): write `list_rows()`, `api.py`;** `feed()` in `app.py` uses
  `list_rows()`. `feed_out` builds each row from `row_info(job, None, prefs)` (its `meta`,
  its card's title and salary) and `job.ranking.score`.
- [x] **Step 4:** PASS, plus all existing web tests. Walk through `api.py` with the author.
- [x] **Step 5:** the five checks; commit `feat(api): the feed's JSON shape`.

### Task 2 (server): `GET /api/feed`, deployed

**Files:**
- Modify: `src/job_finder/web/app.py`
- Test: `tests/test_api.py`

- [x] **Step 1 (Claude Code): tests** through `TestClient`: no login header → 403;
  `/api/feed` → 200 JSON, rows in rank order; `?sort=salary` gives the same titles, in the
  same order, as List's `?view=list&sort=salary` (Review focus 5); `?sort=<x>` → 422;
  `run_in_progress` true during a run (as `test_feed_notes_run_in_progress`).
- [x] **Step 2:** FAIL (404).
- [x] **Step 3 (Claude Code): the route**, in `create_app` after `feed()`:
  `@app.get("/api/feed") def api_feed(sort: Sort = "score") -> FeedOut`, inside `with
  reading() as conn:` and `feed_now(conn)`.
- [x] **Step 4:** PASS; the five checks; commit `feat(api): GET /api/feed`, push. This
  push also carries `d865169` (the Me page's run time).
- [x] **Step 5 (Asus): deploy**, web-only (`docs/plan-deploy-asus.md`): pull, restart
  `job-finder-web`. Claude gives the commands one at a time.
- [x] **Step 6 (phone, browser): open `https://asus.<tailnet>.ts.net/api/feed`:** JSON
  with today's jobs. Also check the Me page's run time (the `d865169` fix).

### Task 3 (app): the libraries, the server address, `baseUrl()` — your function

New ideas: a Gradle plugin and libraries from the version catalog (≈ NuGet packages,
with the versions in one file like `Directory.Packages.props`); `BuildConfig` (≈ a
generated settings class, filled at build time); a top-level function that returns
`String?`.

**Files (app repo):**
- Modify: `gradle/libs.versions.toml`, `build.gradle.kts` (root: the serialization plugin
  `apply false`), `app/build.gradle.kts` (plugin, dependencies, `buildConfig = true`,
  `buildConfigField("String", "SERVER_URL", …)` read from `local.properties`, `""` when
  missing), `app/src/main/AndroidManifest.xml` (`INTERNET` permission)
- Modify (not committed): `local.properties` (`jobfinder.serverUrl=…`, the author types
  the real address)
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/data/ServerAddress.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/data/ServerAddressTest.kt`

**Interfaces:**
- Produces: `fun baseUrl(raw: String): String?`: the address Retrofit can use, or `null`
  when it can't be used (the app then says so, Task 6).

- [x] **Step 1 (Claude Code): the build changes**; `assembleDebug` still passes.
- [x] **Step 2 (Claude Code): tests and a stub** (`TODO()`):
  `baseUrl("https://asus.example.ts.net") == "https://asus.example.ts.net/"`;
  with the slash already there: unchanged; spaces around it trimmed;
  `baseUrl("") == null`; `baseUrl("   ") == null`;
  `baseUrl("http://asus.example.ts.net") == null` (Android blocks plain http);
  `baseUrl("asus.example.ts.net") == null`. FAIL.
- [x] **Step 3: the author writes the body** (4–7 lines). Hints: `trim()`,
  `startsWith()`, `endsWith()`, `takeIf { }` or an early `return null`.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5 (VS Code or Android Studio):** the author adds `jobfinder.serverUrl=https://asus.<tailnet>.ts.net`
  (the real name) to `local.properties`. Check `git status`: the file is not listed.
- [x] **Step 6:** the checks; `git grep -n "ts\.net"`; commit `feat: server address and
  baseUrl() (written by the author)`.

### Task 4 (app): the JSON and Retrofit

New ideas: `@Serializable` (≈ `System.Text.Json` with source generation: the compiler
plugin writes the (de)serialiser), `@SerialName` (≈ `[JsonPropertyName]`), a network
model apart from the app's model; Retrofit's interface (≈ Refit in C#: you write an
interface, the library makes the HTTP calls); `suspend fun` (≈ an `async Task<T>`
method); MockWebServer (a real local HTTP server for tests).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/data/network/FeedDto.kt`
  (`FeedDto`, `FeedRowDto`), `…/data/network/FeedApi.kt` (`FeedApi`, `createFeedApi()`)
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/data/network/FeedApiTest.kt`

**Interfaces:**
- Produces: `@Serializable data class FeedRowDto(@SerialName("posting_id") val postingId: Long, val title: String, val meta: String, val score: Int, val salary: String?)`;
  `@Serializable data class FeedDto(val jobs: List<FeedRowDto>, val capped: Boolean, @SerialName("run_in_progress") val runInProgress: Boolean)`.
- Produces: `interface FeedApi { @GET("api/feed") suspend fun feed(@Query("sort") sort: String = "score"): FeedDto }`
  (no leading slash: it is relative to the base URL);
  `fun createFeedApi(baseUrl: String): FeedApi` (Retrofit with
  `Json { ignoreUnknownKeys = true }`).

- [x] **Step 1 (Claude Code): tests** with MockWebServer: a made-up body like Global
  constraints' (one row with `"salary": null`, one negative score, one extra field the
  app doesn't know) parses into the expected `FeedDto`; the request's path is
  `/api/feed?sort=score`, and `feed("salary")` sends `sort=salary`; a 500 throws
  `HttpException`. Tests use `runTest` (coroutines-test) to call the `suspend fun`.
- [x] **Step 2:** FAIL (doesn't compile).
- [x] **Step 3 (Claude Code): write `FeedDto.kt` and `FeedApi.kt`.**
- [x] **Step 4:** PASS. Walk through with the author: what the plugin generates, why
  the DTO is not `Job`.
- [x] **Step 5:** the checks; commit `feat: FeedApi with Retrofit and kotlinx.serialization`.

### Task 5 (app): `FeedRepository`

New ideas: the repository (Google's data layer: the one place the app gets jobs from;
≈ a C# service class over an `HttpClient`), an extension function (≈ a C# extension
method), a fake in tests (≈ a hand-written test double instead of Moq).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/data/FeedRepository.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/data/FeedRepositoryTest.kt`

**Interfaces:**
- Consumes: `FeedApi`, `FeedRowDto` (Task 4), `Job` (step 2)
- Produces: `fun FeedRowDto.toJob(): Job`; `class FeedRepository(private val api: FeedApi) { suspend fun feed(sort: String = "score"): List<Job> }`

- [x] **Step 1 (Claude Code): tests** with a `FakeFeedApi` (returns a set `FeedDto`,
  records the sort asked for): rows map field by field, order kept, `salary` null
  stays null; the sort is passed on; an exception from the API reaches the caller (the
  repository doesn't hide errors; Task 6 shows them).
- [x] **Step 2:** FAIL. **Step 3 (Claude Code):** write it. **Step 4:** PASS.
- [x] **Step 5:** the checks; commit `feat: FeedRepository`.

### Task 6 (app): the Feed from the Asus, on the phone

New ideas: `produceState` (runs a coroutine while the composable is on screen and turns
its result into state; ≈ `OnInitializedAsync` in Blazor), catching the right exceptions
in a coroutine.

**Files (app repo):**
- Modify: `app/src/main/java/io/github/tardosakan/jobfinder/MainActivity.kt`,
  `app/src/main/res/values/strings.xml` (`feed_loading`: "Loading jobs…",
  `feed_error`: "Couldn't reach the Asus. Is Tailscale on?", `feed_no_server`: "No
  server address: set jobfinder.serverUrl in local.properties.")
- Modify: `…/ui/feed/FeedScreen.kt` (an optional `message: String?` under the header,
  shown instead of the empty text)

- [x] **Step 1 (Claude Code): wire it.** In `MainActivity`: `baseUrl(BuildConfig.SERVER_URL)`;
  `null` → `feed_no_server`. Else `FeedRepository(createFeedApi(url))` (in `remember`, so
  it's built once), and `produceState<List<Job>?>(null)` that calls `feed()`, catching
  only `IOException`, `HttpException`, `SerializationException` (Review focus 3) and
  logging them (`Log.w`, visible in Logcat). `null` → `feed_loading`; error →
  `feed_error`. `sampleJobs` stays for the previews only.
- [x] **Step 2:** a preview with a message; the checks.
- [x] **Step 3 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check: the same
  jobs, in the same order, as the web app's List; a job without salary has no salary
  line; negative scores in orange-ish `tertiary`. Then Tailscale off → `feed_error`, and
  Logcat shows why.
- [ ] **Step 4 (optional, PowerShell): the emulator.** Start it with
  `emulator -avd <name> -dns-server 100.100.100.100` (Tailscale's MagicDNS, step 1's
  Log), Run ▶ on it; write the outcome in the Log.
- [x] **Step 5:** the checks; `git grep -n "ts\.net"`; commit `feat: the Feed from the
  Asus`, push.

### Task 7: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its
  rollback target); `docs/architecture.md`: `web/api.py`; in `docs/plan-android-app.md`
  mark step 3 done; add `baseUrl()` to "Written by me" in `CLAUDE.md`.
- [x] **Step 3:** the five checks; commit `docs: Android step 3 done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Deploy (Task 2 Step 5): 2026-10-26, web-only, `c3ef345` (with `d865169`); 975 tests
  passed on the Asus; `job-finder-web` active after the restart. Rollback target: `748dcd1`.
  Phone browser: `/api/feed` shows the JSON. The run-time fix (`d865169`) could not be
  seen: it only touches runs from before the switch to winter time (its test covers it).
- Phone check (Task 6 Step 3): 2026-10-26, over USB: "Loading jobs…", then the real jobs
  from the Asus. Tailscale off: the error line, and the reason in Logcat (`JobFinder`).
- Emulator (Task 6 Step 4): skipped (optional; the phone covers it).
- Other findings:
  - 2026-10-26, Task 3: the author asked for beginner-level hints for "your function"
    parts, without C# comparisons (saved to memory). `baseUrl()`: one slip
    (`endsWith("https://")`), caught by `keepsAFinalSlash`. Also tested: `"https://"`
    alone is `null`. Claude wrote `jobfinder.serverUrl` into `local.properties` from
    `tailscale status --json` (the name is never printed).
