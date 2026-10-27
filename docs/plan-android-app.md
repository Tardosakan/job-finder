# Native Android app — Design

Date: 2026-10-23 · Status: approved by the author 2026-10-23 (Claude's calls included) · Priority 5 of `docs/roadmap.md` §8
(after the restyle, finished with R6). This document covers the whole path: the JSON API on
the Asus and the app. Each step later gets its own task plan (`docs/plan-android-step-N.md`). Step 10 was split into 10a and 10b with the author on
2026-10-27 (`docs/plan-android-step-10a.md`, `docs/plan-android-step-10b.md`).

## Why

The phone app is a PWA today. The author chose a native Android app (Kotlin + Jetpack
Compose) on 2026-10-23, **to learn modern Android development**, which is new to them
(no Kotlin, Java or Android Studio before; they know C# and, from this project, Python).
The web app stays the prototype: designs are settled there, then copied into the app.

The app reads the same data as the web app, but it draws its own screens. So the Asus
needs a second way to answer: plain data (JSON) instead of finished pages. That is the
JSON API.

## Goals

- A native app that does what the web app does today: the Feed (list), a job's detail,
  swiping and undo, Saved and Mark applied, the read-only Filters, Me, the run status.
- The author **understands every part of their app** and can change a screen alone.
- **One new idea per step**, explained before it is used, compared to C#.
- **Current tools, the way Android developers use them in late 2026** (Google's
  architecture recommendations, stable libraries), so what the author learns carries over
  to a job.

## Non-goals (for this path)

- No Play Store release: the app is installed from Android Studio (debug build, USB or
  Wi-Fi debugging).
- No offline mode or local database at first (a later step may add one, see "Later").
- No new features beyond the web app's. New screens (master CV, application steps) come
  with their own backend later, prototyped on the web first.
- No iOS, no Kotlin Multiplatform.
- The web app is not removed. It keeps working beside the API.

## Anti-goals (a failure even if the app works)

- **The author doesn't understand their own code** (Claude wrote it all). Guard: every
  step has an explanation of its new idea, a C# comparison, and a "your function" in
  Kotlin (5–10 lines that matter), as in the Python plans.
- **Outdated ways**: XML layouts, `AsyncTask`, `LiveData` as the default, Navigation 2
  string routes, `kapt`, Groovy build files. Each step's plan names the current way and
  the version used.
- **Too much at once**: a step that brings in several new libraries or ideas.
- **The web app breaks** while the API is added (its tests must stay green, its rules
  unchanged).

## Constraints (from this repo's rules)

- Every request needs `Tailscale-User-Login` = `ALLOWED_TAILSCALE_LOGIN`. `tailscale serve`
  sets that header for the phone's requests, so the app gets it for free over the tailnet.
- POSTs must be JSON and not cross-site (the existing CSRF check). The app's HTTP client
  sends `Content-Type: application/json` and no `Sec-Fetch-Site`, so it passes unchanged.
- GETs open the DB `query_only`. The web package never imports `enrich`, `pipeline` or
  `extract.ai` (tests enforce it): the API lives in the web package and obeys the same.
- **The real tailnet name never goes into either repo.** The app reads the server address
  from a git-ignored file (`local.properties` → `BuildConfig`), the docs write `<tailnet>`.
- Real ads never go into either repo: the app's tests use made-up jobs.
- Web-only deploys stay as today (pull, restart `job-finder-web`); no migration is
  expected for the API.

## Decided

### With the author

1. **Bit by bit.** The API is not built all at once. Each step adds one app screen or
   feature **and** the API endpoint it needs, deployed and tried on the phone.
2. **A separate repo on Windows** for the app: `C:\Users\laube\projects\job-finder-android`
   (from WSL: `/mnt/c/Users/laube/projects/job-finder-android`). Android Studio runs on
   Windows and builds over the WSL file share are slow. Claude reads, writes and builds
   it from WSL (through `gradlew.bat`), so it can check the author's code. A new GitHub
   repo under the author's account.
3. **Plans stay in this repo's `docs/`**, as Markdown, like every other plan. The app
   repo gets a README and a short `CLAUDE.md` (its checks, its rules, a link here).
4. **Learning style** as in this repo's `CLAUDE.md`: plain words, one step at a time, say
   which window, compare to C#, "your function" pieces.

### Claude's calls (approved with the design)

5. **The stack**, from Google's architecture recommendations
   (developer.android.com/topic/architecture/recommendations, read 2026-10-23):
   - Kotlin, Jetpack Compose, Material 3; one Activity.
   - Gradle Kotlin DSL with a version catalog (`libs.versions.toml`); versions are
     pinned in step 1 to the current stable ones (Compose BOM 2026.09.00 or newer).
   - **Layers:** UI (Compose screens + a `ViewModel` per screen) and data (a repository
     over the API). No domain layer (Google: only for big apps).
   - **State:** each ViewModel exposes one `uiState: StateFlow<…>`; screens collect it
     with `collectAsStateWithLifecycle`. Coroutines for every network call.
   - **Navigation 3** (stable 1.2.0, Google's recommendation for Compose apps).
   - **Networking: Retrofit + OkHttp + kotlinx.serialization.** The most common choice
     in Android-only teams; Ktor is the alternative when an app goes multiplatform.
   - **Dependency injection: manual first, then Hilt.** Google allows manual DI for small
     apps. Starting manual shows what DI does; Hilt comes in as its own step once there
     are several screens (it is then the industry default).
   - **Tests:** JUnit unit tests for ViewModels and the repository (a fake API), with
     `kotlinx-coroutines-test`; MockWebServer for the JSON parsing. Compose UI tests
     come as their own step.
   - **Checks** (the app repo's "five checks"): build, unit tests, Android lint, and a
     formatter/linter (ktlint through Spotless, or detekt), settled in step 1.
6. **The API's shape:**
   - Under `/api/` beside the pages (`/api/feed`, `/api/jobs/{id}`, …), in the same
     FastAPI app, behind the same login and CSRF checks. Pydantic response models, so
     each endpoint's JSON shape is typed and tested.
   - **Display texts come from the server** where a rule makes them (salary text, the
     ad's age, "Why this score" lines, Filters lines): `display.py` already builds them
     and is tested; the app doesn't copy those rules into Kotlin. Raw values come too
     where the app needs them (ids, the score as a number, ISO dates), and the app
     formats simple things itself (a date as "21 Oct"). The texts are English, from
     the same catalogue.
   - Field names in `snake_case`; the app maps them with `@SerialName` or a naming
     strategy (a small Kotlin lesson of its own).
   - No version prefix (`/api/v1`): one user, one app, deployed together.
7. **The server address**: `https://asus.<tailnet>.ts.net`, read from `local.properties`
   (git-ignored) into `BuildConfig`. The emulator reaches it through Tailscale on the
   Windows host.
8. **One server: the live Asus.** There is no dev server (the dev PC's DB is a stale copy,
   and without `tailscale serve` no login header arrives; faking it would bend the login
   rule). So each API step is deployed before the app uses it, as web phases are today.
   The app's automated tests never touch it (fakes and MockWebServer). Swipes made while
   trying a step are real decisions, as they are in the web app; a slip is undone in the
   app, or with `job-finder swipes --clear` for test swipes.
9. **Share-to-app (8d) is not part of this path.** The app replaces the PWA for daily use
   at the end; the web app keeps running anyway. Share-to-app gets its own design later
   as the app's share target (it needs the AI read, which the web package must never
   import, so a queue or the worker).

## The steps

Each step: one new main idea for the author, the endpoint (if any), the screen, tests on
both sides, a deploy, a phone check. The order follows the roadmap (§8 priority 5).

| Step | The app gains | The API gains | New idea for the author |
|---|---|---|---|
| 1 ✅ (2026-10-26) | A new project that shows "Hello" on the phone; check that the Windows PC is on the tailnet with the same login as the phone (else: test on the phone over USB only) | — | Android Studio, Gradle, the emulator, running on the phone (USB debugging, the author's own phone), Logcat; Kotlin basics (val/var, functions, null safety) |
| 2 ✅ (2026-10-26) | A screen of made-up jobs (no network yet) | — | Compose: composables, `LazyColumn`, previews; data classes |
| 3 ✅ (2026-10-26) | The real Feed list from the Asus | `GET /api/feed` (List's rows, with its sorts) | Coroutines, Retrofit, kotlinx.serialization, the repository |
| 4 ✅ (2026-10-26) | Loading and error states; pull to refresh | — | ViewModel, `StateFlow`, a sealed `UiState` (Loading / Ready / Error) |
| 5 ✅ (2026-10-26) | Tap a row: the job's detail | `GET /api/jobs/{id}` | Navigation 3: routes, the back stack, passing an id |
| 6 ✅ (2026-10-26) | Interested / Pass, and Undo | `POST /api/decisions`, `POST /api/decisions/{id}/undo` | Sending data, optimistic updates, a snackbar |
| 7 ✅ (2026-10-26) | Saved and Mark applied | `GET /api/saved`, `POST /api/decisions/{id}/applied` | A second list with its own ViewModel; reusing components |
| 8 ✅ (2026-10-26) | Hilt replaces the manual wiring | — | Dependency injection with Hilt |
| 9 ✅ (2026-10-27) | Swiping cards (drag gestures) | — (step 6's endpoints) | Gestures and animation in Compose |
| 10a ✅ (2026-10-27) | The web's look: colours, font, top bars (no bottom bar), Saved's stage chips, the card's richer front | `/api/feed` gains the card's fields and `to_decide` | Theming: `ColorScheme`, `CompositionLocal`, a bundled font; a custom `Layout` |
| 10b ✅ (2026-10-27) | Filters (read-only), Me (Dark \| Light kept; Cards at every start, the author's choice), run status | `GET /api/filters`, `GET /api/status` | Settings with DataStore |
| 11 ✅ (2026-10-27) | UI tests for the main screens | — | Compose UI testing |

Then the app replaces the PWA on the phone for daily use (decision 9).

## Left to the builder (each step's task plan)

- Exact library versions (current stable on the day of step 1), `minSdk` (Android Studio's
  default), the app's package name (`dev.<author>.jobfinder` or similar).
- Endpoint details: exact field lists, error bodies (the web app's `{"detail": …}`), the
  feed's paging or cap (List shows up to `feed_list` rows today).
- Where API routes live in the web package (a router module), and the tests' fixtures.
- How each step splits its "your function".
- The app's icon and colours: from the design system in `docs/design/design-system/`.

## Later (not in this path)

- A local cache (Room) so the app opens offline.
- Push notifications for a finished run (instead of the Discord message).
- The new screens of stage A (master CV, tailored CV, application tracking), web first.
