# Android step 1: "Hello" on the phone — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a new Android project in its own repo shows "Hello" on the author's phone, the
app repo has its checks, and we know whether the Windows PC can reach the Asus over the
tailnet with the author's login.

**Architecture:** no app architecture yet: one Activity, one composable, one plain Kotlin
function with unit tests. Most of this step is tooling: Android Studio on Windows, the repo
under `C:\Users\laube\projects\job-finder-android`, built by Android Studio and by Claude
from WSL through `gradlew.bat`.

**Tech stack:** Android Studio (current stable), Gradle Kotlin DSL + version catalog,
Kotlin, Jetpack Compose + Material 3 (Compose BOM 2026.09.00 or newer), JUnit, Spotless +
ktlint, Tailscale for Windows.

**Spec:** `docs/plan-android-app.md`, step 1 row and decisions 2, 3, 5, 7 (approved
2026-10-23).

## Global constraints

- Current ways only (design anti-goals): Kotlin DSL (`*.gradle.kts`), `libs.versions.toml`,
  Compose (no XML layouts), no `kapt`. The "Empty Activity" template gives all of these;
  if it doesn't, stop and say so.
- The real tailnet name never goes into either repo or this plan: write `<tailnet>`.
  `local.properties` stays git-ignored.
- Package name `io.github.tardosakan.jobfinder` (the GitHub account; no domain needed).
  `minSdk`: the template's default.
- Learning style (`CLAUDE.md`): one step at a time, name the window (Claude Code / WSL /
  PowerShell / Android Studio / phone), explain each command, compare to C#.
- The author's phone is the real one; nothing in this step touches the live Asus except
  opening the web app in a browser.

## Review focus

1. **The Windows PC is on the tailnet with a different login** (or none): the web app
   answers 403. Expected: we notice, record outcome B, and later steps test on the phone
   only. → Task 2, Step 4.
2. **The phone is not seen** (`adb devices` empty or "unauthorized": USB in charge-only
   mode, missing driver, the "Allow USB debugging?" prompt not accepted). Expected:
   a fallback that works, Wireless debugging. → Task 4, Steps 2–3.
3. **Git sees every file changed** after building from both Windows and WSL (CRLF vs LF,
   the executable bit on `/mnt/c`). Expected: `git status` stays clean. → Task 5, Step 5.
4. **`greeting()` at the edges**: a blank or space-only name, hours 11/12 and 17/18, and an
   hour outside 0–23. → Task 7 tests.
5. **`local.properties` committed by accident** (it holds `sdk.dir` now and the server
   address from step 3). → Task 5, Step 4.

---

### Task 1: Android Studio on Windows

New idea: the IDE (≈ Visual Studio) and the Android SDK (≈ the .NET SDK + targeting packs).

- [x] **Step 1 (PowerShell):** `winget install Google.AndroidStudio`. Explain winget
  (Windows' package manager, like `apt` in WSL).
- [x] **Step 2 (Android Studio):** first start, setup wizard "Standard". It downloads the
  SDK, platform tools (`adb`) and an emulator image. Check: Settings → Languages &
  Frameworks → Android SDK shows the newest stable API level installed.
- [x] **Step 3 (PowerShell):** set `JAVA_HOME` for the user to Android Studio's bundled
  JDK, so `gradlew.bat` finds Java outside the IDE:
  `[Environment]::SetEnvironmentVariable("JAVA_HOME", "C:\Program Files\Android\Android Studio\jbr", "User")`.
  Check (new PowerShell): `& "$env:JAVA_HOME\bin\java" -version` prints a version.
- [x] **Step 4:** write the Android Studio version into this plan's Log (below).

### Task 2: Tailscale on Windows, and the login check

Why: decision 7 lets the emulator reach the Asus through the Windows host. That works only
if Windows is on the tailnet **with the same login as the phone** (`tailscale serve` sets
`Tailscale-User-Login` from it, and the web app checks it).

- [x] **Step 1 (PowerShell):** `winget install tailscale.tailscale`, then log in from the
  tray icon with the same account as the phone.
- [x] **Step 2 (PowerShell):** `tailscale status`: the Asus is listed. Explain the columns.
- [x] **Step 3 (PowerShell):** `tailscale whois <this PC's tailnet IP>` (from step 2's
  first line): the user shown must be `ALLOWED_TAILSCALE_LOGIN`.
- [x] **Step 4 (browser on Windows):** open `https://asus.<tailnet>.ts.net`. Outcome **A**:
  the Feed appears → the emulator can be used from step 3 on. Outcome **B**: 403 or no
  answer → the phone over USB/Wi-Fi only. Write the outcome into the Log. (No swiping here:
  decisions are real.)

### Task 3: the new project, on the emulator

New ideas: Gradle (≈ MSBuild + NuGet), the version catalog (≈ `Directory.Packages.props`),
the Activity (≈ the app's `Main`), a composable (≈ a Razor/Blazor component, but a function).

- [x] **Step 1 (PowerShell):** `mkdir C:\Users\laube\projects`.
- [x] **Step 2 (Android Studio):** New Project → "Empty Activity" (the Compose one). Name
  `Job Finder`, package `io.github.tardosakan.jobfinder`, save location
  `C:\Users\laube\projects\job-finder-android`, build language Kotlin DSL, minSdk default.
  Wait for the first Gradle sync.
- [x] **Step 3 (Claude Code):** read the project from WSL and walk through it with the
  author: `settings.gradle.kts`, `build.gradle.kts` (root and `app/`),
  `gradle/libs.versions.toml`, `AndroidManifest.xml`, `MainActivity.kt`. Check the
  constraints: `.kts` files, a catalog, no `kapt`, Compose BOM ≥ 2026.09.00 (if older, bump
  it in the catalog to the current stable and sync).
- [x] **Step 4 (Android Studio):** Device Manager → create a virtual device (a Pixel, the
  newest stable image) → Run ▶. Check: the template's "Hello Android!" appears.
- [x] **Step 5 (Android Studio):** change the text to "Hello" in `MainActivity.kt`, Run
  again (and try Apply Changes, ≈ Hot Reload). Check: "Hello" on the emulator.
- [x] **Step 6 (optional, outcome A only):** in the emulator's Chrome, open
  `https://asus.<tailnet>.ts.net`. Write into the Log whether it loads (it tells us now
  whether step 3 can test on the emulator).

### Task 4: on the phone, and Logcat

New ideas: developer options, `adb` (the bridge between PC and phone), Logcat (≈ the
Output → Debug window).

- [x] **Step 1 (phone):** Settings → About phone → tap "Build number" 7 times → Developer
  options → USB debugging on.
- [x] **Step 2 (phone + Android Studio):** USB cable, phone in "File transfer" mode, accept
  "Allow USB debugging?" (tick "Always allow"). Check (PowerShell):
  `& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" devices` lists the phone as
  `device`, not `unauthorized`.
- [x] **Step 3 (fallback, if step 2 fails):** *(not needed: USB worked)* Developer options → Wireless debugging →
  "Pair device with pairing code"; Android Studio → Device Manager → Pair Devices Using
  Wi-Fi. (PC and phone on the same Wi-Fi.) Write which way worked into the Log.
- [x] **Step 4 (Android Studio):** pick the phone in the device list → Run ▶. Check:
  "Hello" on the phone; the app stays installed after unplugging.
- [x] **Step 5:** in `MainActivity.onCreate`, `Log.d("JobFinder", "started")`. Run, open
  Logcat, filter `tag:JobFinder`. Check: the line appears once per start.

### Task 5: the repo, GitHub, and building from WSL

**Files (app repo):** Create `.gitattributes`; check `.gitignore` (template).

- [x] **Step 1 (Claude Code):** `.gitattributes`: `* text=auto eol=lf`, `*.bat text
  eol=crlf`, `*.jar binary`. Explain line endings (Windows CRLF vs LF).
- [ ] **Step 2 (WSL):** in `/mnt/c/Users/laube/projects/job-finder-android`: `git init -b
  main`, `git config core.fileMode false` (`/mnt/c` reports every file as executable).
  One git: always the WSL one for this repo (written into the app's `CLAUDE.md`, Task 6).
- [x] **Step 3 (Claude Code):** build from WSL: `cmd.exe /c gradlew.bat assembleDebug`
  run in the repo folder. Expected: `BUILD SUCCESSFUL`. (If Java is not found, `JAVA_HOME`
  from Task 1 Step 3 is missing: restart WSL with `wsl --shutdown` in PowerShell.)
- [x] **Step 4 (WSL):** `git add -A && git status`. Check: no `local.properties`, no
  `build/`, `.gradle/`, `.idea/workspace.xml`. `git ls-files | grep local.properties`
  prints nothing.
- [x] **Step 5:** first commit `chore: new Android project (Empty Activity)`. Then build
  once in Android Studio and once from WSL; check `git status` is clean after both.
- [x] **Step 6 (WSL):** `gh repo create Tardosakan/job-finder-android --private --source .
  --push`. Check: the repo on GitHub shows the commit.

### Task 6: the app's checks, README and `CLAUDE.md`

Decision 5 leaves the formatter open; **choice: Spotless with ktlint** (≈ `ruff format` +
`ruff check` in one; detekt is heavier and can come later if needed).

**Files (app repo):** Modify `gradle/libs.versions.toml`, root `build.gradle.kts`; create
`README.md`, `CLAUDE.md`, `.editorconfig` (ktlint reads its rules there: the
`ktlint_function_naming_ignore_when_annotated_with = Composable` line, since composables
start with a capital letter).

- [x] **Step 1:** add the Spotless plugin (current stable) through the catalog and apply it
  in the root `build.gradle.kts` for `**/*.kt` and `**/*.kts` with ktlint.
- [x] **Step 2:** `cmd.exe /c gradlew.bat spotlessApply`, then commit the reformatting
  alone (`style: format with ktlint`), so later diffs stay readable.
- [x] **Step 3:** the four checks, one command:
  `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug`.
  Expected: `BUILD SUCCESSFUL`. Fix lint warnings the template brings, or note why not.
- [x] **Step 4:** `CLAUDE.md` (short): what the app is, link to
  `job-finder/docs/plan-android-app.md`, the checks command, the rules (WSL git only, no
  tailnet name, no real ads in tests, `local.properties` ignored, current ways only).
  `README.md`: what it is, how to build and run. Commit `docs: README and CLAUDE.md`
  and `build: Spotless + ktlint check` (two commits), push.

### Task 7: Kotlin basics and `greeting()` — your function

New ideas: `val`/`var` (≈ C# `var`, with `val` read-only), functions with expression
bodies, `String?` (≈ C# nullable reference types, but an error, not a warning), `?.` and
`?:` (≈ `??`), `when` (≈ the switch expression), string templates (≈ `$"..."`), JUnit
(≈ xUnit).

**Files (app repo):**
- Create: `app/src/main/java/io/github/tardosakan/jobfinder/Greeting.kt`
- Modify: `app/src/main/java/io/github/tardosakan/jobfinder/MainActivity.kt`
- Test: `app/src/test/java/io/github/tardosakan/jobfinder/GreetingTest.kt`
  (the template's `ExampleUnitTest.kt` and `ExampleInstrumentedTest.kt` were already deleted
  in Task 6: ktlint rejects their wildcard imports)

**Interfaces:**
- Produces: `fun greeting(name: String?, hour: Int): String` (top-level, no class).

- [x] **Step 1: Write the tests** (JUnit, the template's version), `GreetingTest`:
  - `greeting("Anna", 9) == "Good morning, Anna"`;
  - `greeting("Anna", 12) == "Good afternoon, Anna"`, and hour 17 the same;
  - `greeting("Anna", 18) == "Good evening, Anna"`, and hours 23 and 4 the same;
  - hour 5 is morning, hour 11 is morning;
  - `greeting(null, 9)`, `greeting("", 9)`, `greeting("   ", 9)` all `== "Good morning"`;
  - `greeting("  Anna ", 9) == "Good morning, Anna"` (trimmed);
  - hours −1 and 24: `assertThrows(IllegalArgumentException::class.java) { ... }`.
- [x] **Step 2: The stub**: signature, KDoc (≈ XML doc comments), body `TODO()`. Run
  `cmd.exe /c gradlew.bat testDebugUnitTest`: expected FAIL (`NotImplementedError`).
- [x] **Step 3: The author writes the body** (5–10 lines): `require(hour in 0..23)`, a
  `when` over ranges for the time of day, the name trimmed and blank treated as missing.
- [x] **Step 4:** run the tests: PASS. Then show it: `MainActivity` calls
  `greeting(null, LocalTime.now().hour)` for the screen's text and logs it with
  `Log.d("JobFinder", ...)`. Run on the phone: the greeting and the Logcat line match.
- [x] **Step 5:** the four checks; commit `feat: greeting() (written by the author)`, push.

### Task 8: wrap up in this repo

- [x] **Step 1:** fill in the Log below (versions from `libs.versions.toml`, outcomes).
- [x] **Step 2:** `docs/history.md` entry (newest first): step 1 done, the app repo's link,
  outcome A or B. In `docs/plan-android-app.md`, mark step 1 done.
- [x] **Step 3:** this repo's five checks (docs only, but they must stay clean); commit
  `docs: Android step 1 done`, push. Offer the "where we are" note, then remind `/clear`.

## Log (filled in while doing the step)

- Android Studio version: 2026.2.1 (SDK platform API 37)
- Java (bundled JBR): 25.0.3
- AGP / Kotlin / Gradle / Compose BOM / Spotless / ktlint: 9.4.1 / 2.4.21 / 9.6.0 / 2026.09.00 / 8.10.4 / 1.8.0
- `minSdk` / `targetSdk`: 26 / 37 (the template's 24 raised to 26 for `java.time.LocalTime` in Task 7 Step 4; lint then asked to merge `mipmap-anydpi-v26` into `mipmap-anydpi`)
- Tailnet login check (Task 2): A (2026-10-26, the Feed opens in the Windows browser)
- Emulator reaches the Asus (Task 3 Step 6): no (2026-10-26, `DNS_PROBE_FINISHED_NXDOMAIN`: the emulator's DNS does not know MagicDNS names; fix in plan step 3, e.g. start the emulator with `-dns-server 100.100.100.100`)
- Phone connected by: USB (2026-10-26, `adb devices` lists it as `device`)
- Other findings (2026-10-26):
  - The project was first named "Job FInder" (typo); fixed in 6 files, then `.idea/` deleted
    so Android Studio re-imported the module. `.idea/` is git-ignored as a whole.
  - The template's example tests were deleted in Task 6 (ktlint: wildcard imports); lint's
    14 template warnings fixed (libraries bumped, unused `colors.xml`, redundant label).
  - Logcat: `tag:` matches substrings (`VRI[jobfinder]`, `sakan.jobfinder`); `tag=:` and
    `tag~:` gave nothing here. `package:mine` is the usable filter for now.
  - Run ▶ runs the selected run configuration: `app` installs on the phone; `GreetingTest`
    and preview configurations do not (device box greyed out).
  - **Open:** `spotlessCheck` failed twice without a message right after files changed,
    then passed unchanged on the rerun. Watch it; check the real exit code, not grep.
