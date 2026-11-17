# The Android app in Hungarian and English, with My searches — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 6 of the iPhone design: the Android app speaks Hungarian or English (the
account's choice, the same one the web uses), and has the My searches screen.

**Architecture:** Repo `job-finder-android` (WSL `/mnt/c/Users/laube/projects/job-finder-
android`; its checks: `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
assembleDebug`). Hungarian is `res/values-hu/strings.xml`; the choice is Android's per-app
language through AppCompat (`AppCompatDelegate.setApplicationLocales`, which needs
`AppCompatActivity` below Android 13; minSdk is 26). The account's `language` on the
server (`/api/settings`, schema 20) is the truth: Settings and the app's start apply it,
so the web, the app and the server's own labels always agree. My searches calls the
server's `/api/searches` (Part 3b). No server change.

**Tech Stack:** Kotlin, Jetpack Compose, Hilt, Retrofit + kotlinx.serialization,
AppCompat, JUnit + Robolectric Compose tests.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 6 (and Part 2
for the language, Part 3b for My searches).

## Claude's calls

1. **The account's language wins** when the app loads Settings or starts: a choice made
   on the web shows on the phone at the next start. A tap in the app's Settings applies at
   once and saves to the account.
2. **The "429 limit message"** of the spec's Part 6 is gone: Part 1 became a worker
   refusal (`docs/plan-daily-limit.md`), whose words the app already shows (Saved's
   "CV failed: …", the Master CV's banner). Task 1 only checks the HU text arrives.
3. **Hungarian words** follow the web's `strings/hu.toml` where both say the same thing
   (one voice across web and app); app-only strings (notifications, picker) are new.
4. The language names ("Magyar", "English") are `translatable="false"`.

## Global Constraints

- The Android repo's rules: git from WSL only; Kotlin DSL; versions in
  `gradle/libs.versions.toml`; Compose only; real ads never in tests; `<tailnet>` only.
- Every user-visible word in `values/strings.xml` and `values-hu/strings.xml`
  (lint's `MissingTranslation` is an error); no English left in Kotlin UI code.
- The checks before every commit (`BUILD SUCCESSFUL`).

## Review Focus

1. A first start on a phone set to Hungarian, account "en": the app ends in English
   (the account wins), with no loop of recreations.
2. Settings opened while offline: the language switch shows the app's current language,
   a tap still switches the app and says "Not saved" if the save fails.
3. Plurals in Hungarian (`one`/`other` both present; Hungarian uses the same noun form).
4. A My searches refusal shows the server's words (already in the account's language).
5. Android 8–12 (no system per-app language): the choice survives a restart
   (`autoStoreLocales`).

---

### Task 1: Every word in Hungarian

**Files:** create `app/src/main/res/values-hu/strings.xml`; modify
`res/values/strings.xml` (new: `greeting_morning` "Good morning", `greeting_afternoon`
"Good afternoon", `greeting_evening` "Good evening", `photo_unreadable` "This picture can't be
opened. Try another one."), `Greeting.kt` (`dayPart(hour: Int): DayPart` with `DayPart
{ MORNING, AFTERNOON, EVENING }`; `greeting()` keeps its contract and uses it),
`ui/me/MeRoute.kt` (the greeting from the strings), `ui/cv/PhotoRoute.kt`
(`UNREADABLE` → the string); tests `app/src/test/.../StringsTest.kt` (new),
`GreetingTest.kt`.

HU for the new ones: "Jó reggelt", "Jó napot", "Jó estét",
"Ez a kép nem nyitható meg. Próbálj egy másikat."

- [ ] **Step 1: Failing tests.** `StringsTest.huHasEveryKey` (parse both XML files from
  `src/main/res`: every `string`/`plurals` name in `values` that isn't
  `translatable="false"` is in `values-hu`, and every HU plural has `one` and `other`);
  `StringsTest.placeholdersMatch` (each HU string has the same `%1$s`/`%1$d` set as its EN
  one); `GreetingTest.dayPartFollowsTheHours` (5→MORNING, 11→MORNING, 12→AFTERNOON,
  17→AFTERNOON, 18→EVENING, 4→EVENING).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Write `values-hu/strings.xml` (all 198 strings and 13 plurals), the new
  EN strings, `dayPart`, and use them.
- [ ] **Step 4:** The checks pass.
- [ ] **Step 5:** Commit `feat: the app in Hungarian (values-hu)`.

### Task 2: The language switch (the account's, through AppCompat)

**Files:** `gradle/libs.versions.toml` + `app/build.gradle.kts` (`androidx.appcompat`),
`MainActivity.kt` (`AppCompatActivity`), `res/values/themes.xml` (parent
`Theme.AppCompat.DayNight.NoActionBar`, same `windowBackground`),
`res/xml/locales_config.xml` (`hu`, `en`), `AndroidManifest.xml` (`android:localeConfig`;
the `AppLocalesMetadataHolderService` with `autoStoreLocales=true`),
`data/network/SettingsDto.kt` (`language: String? = null`; `LanguageInDto(language)`),
`data/network/FeedApi.kt` (`saveLanguage`), `data/FeedRepository.kt` (`language()`,
`setLanguage()`), create `ui/me/LanguageViewModel.kt` and `AppLanguage.kt`
(`interface AppLanguage { fun current(): String?; fun apply(tag: String) }` with the
AppCompat one bound in `di/AppModule.kt`), `ui/me/SettingsScreen.kt` (a Language section:
Magyar | English, "Not saved"), `navigation/AppNav.kt` (load at start and on Settings);
tests `LanguageViewModelTest.kt`, `SettingsScreenTest.kt`, `FakeFeedApi.kt`.

Strings: `me_language` "Language" (HU "Nyelv"), `language_hu` "Magyar",
`language_en` "English" (both `translatable="false"`).

- [ ] **Step 1: Failing tests.** `LanguageViewModelTest`: `loadAppliesTheAccounts`
  (server "en", app "hu" → `apply("en")` once, state EN); `loadSameLanguageAppliesNothing`;
  `chooseAppliesAtOnceAndSaves` (apply before the answer; server got "hu");
  `chooseFailedSaysNotSavedButKeepsTheAppsLanguage`; `noServerShowsTheAppsLanguage`;
  `oldServerWithoutLanguageAppliesNothing` (`language = null`). `SettingsScreenTest.
  languageSwitchShowsTheChoice` (Magyar pressed for HU; a tap calls back with "en").
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build it as the files above say; the view model follows `PayViewModel`
  (saves in tap order, the last tap wins).
- [ ] **Step 4:** The checks pass; `assembleDebug` installs and starts on the emulator if
  one is running (else the author's phone check).
- [ ] **Step 5:** Commit `feat: Settings → Language, the account's choice (per-app language)`.

### Task 3: My searches

**Files:** create `data/network/SearchesDto.kt` (`SearchDto(id, keyword, pages)`,
`SearchesDto(searches, maxSearches, maxPages)`, `SearchInDto(keyword, pages)`),
`ui/searches/SearchesViewModel.kt`, `SearchesScreen.kt`, `SearchesRoute.kt`; modify
`FeedApi.kt` (`searches()`, `addSearch()`, `removeSearch(id)` with the JSON header),
`FeedRepository.kt`, `navigation/Keys.kt` (`SearchesKey`, on top of Me),
`navigation/AppNav.kt`, `ui/me/MeScreen.kt` + `MeRoute.kt` (an item after Filters), both
strings files; tests `SearchesViewModelTest.kt`, `SearchesScreenTest.kt`, `MeScreenTest.kt`.

Strings (HU from the web's `[searches]`): `searches_title`, `searches_sub`,
`searches_intro`, `searches_keyword`, `searches_pages`, `searches_add`, `searches_remove`
("Remove %1$s"), `searches_empty`, `searches_next_run`, `searches_failed` ("Couldn't
save. Try again." / "Nem sikerült menteni. Próbáld újra.").

- [ ] **Step 1: Failing tests.** `SearchesViewModelTest`: loads the list; add normalises
  nothing itself and shows the server's list and the next-run line; a 422/409 shows
  `problemText` (the server's words); offline shows `searches_failed`; remove redraws;
  two quick adds don't double-post (Add off while saving). `SearchesScreenTest`: chips with
  "Remove …" descriptions, the field, 1 | 2 with 2 checked, the empty line.
  `MeScreenTest.meOpensMySearches`.
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build it.
- [ ] **Step 4:** The checks pass.
- [ ] **Step 5:** Commit `feat: My searches on Android`.

### Task 4: The server repo's docs

- [ ] `docs/history.md` / the "where we are" note at the end (with the author), the spec's
  Part 6 marked done, and the phone check list: Settings → Language both ways, the web's
  choice arriving at the next start, My searches add/remove/refusal, the HU greeting.
