# Android step 10a: the web's look — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app looks like the web app: its colours (dark and light), the Instrument Sans
font, the web's top bar instead of the bottom tab bar, the Saved stage chips, and the
web card's richer front (posted date, company, fact tags, key tasks, requirements, the
salary block). `/api/feed` sends the fields the card needs.

**Architecture:** theming lives in `ui/theme/`: a Material 3 `ColorScheme` per theme built
from the web's tokens (`app.css`, `docs/design/design-system/tokens.json`), two colours
Material has no slot for (the warning container) in a small `JobFinderColors` handed down
with a `CompositionLocal`, and a `Typography` in Instrument Sans (a variable font bundled
in `res/font`). Each screen gets its own `Scaffold` with a Material 3 `TopAppBar` (title,
a count under it, actions), as the web's `.jf-topbar`; `AppNav` loses the bottom bar and
`openTab()` becomes `openSaved()`. The card's front gets its fields from `/api/feed`
(display texts made on the server, as decision 6 says); key tasks show only as many whole
tasks as fit, a rule in the pure function `wholeItemsThatFit()` (your function) that a
small custom `Layout` asks.

**Tech stack:** nothing new in the build. Material 3 `ColorScheme`, `Typography`,
`TopAppBar`, `Scaffold`; `staticCompositionLocalOf`; `Font` with `FontVariation`
(variable fonts, API 26+, our `minSdk`); Compose `Layout`. Server: Pydantic models in
`web/api.py`.

**Spec:** `docs/plan-android-app.md`, step 10 (split into 10a and 10b, below), and the
leftovers from step 7's Log ("the web's top bars, stage chips, colours and fonts") and step
9's plan ("the web card's richer front … comes with step 10's layout work"). The look to
copy: `src/job_finder/web/static/app.css`, `templates/_card.html`, `base.html`,
`saved.html`, and the design system in `docs/design/design-system/`.

## Decided with the author (2026-10-27)

1. **Step 10 is split.** 10a (this plan): the web's look. 10b: Filters, Me (theme choice
   and Cards | List kept in DataStore), the run status, `GET /api/filters` and
   `GET /api/status`. One main idea each: theming, then DataStore.
2. **The web's top bar, no bottom bar.** The Feed's bar: "Feed", "N to decide" under it,
   a Saved icon on the right (10b adds the Filters icon and the round Me button with its
   problem dot). Saved's bar: a back arrow, "Saved", "N jobs" under it. Back from Saved
   goes to the Feed.

## Claude's calls (in this plan)

3. **The greeting leaves the Feed** (the top bar says "Feed", as on the web). `greeting()`
   stays: `MainActivity` still logs it, and 10b shows it on Me.
4. **Light or dark follows the phone's setting** until 10b adds the Dark | Light choice.
   Dynamic colour (Android 12's wallpaper colours) is switched off: the app's colours are
   the web's.
5. **The count "N to decide" counts all the Feed's jobs**, not only the rows sent (the
   feed is capped at `FEED_LIST` = 100): the server adds `to_decide`; the app keeps
   `more = to_decide − rows sent` and shows `jobs.size + more`, so a decision lowers it.
6. **Icons stay vector drawables** written from Material Symbols Rounded paths (as
   `ic_feed`), not the web's icon font: the ones the card and the bars need.
7. **The font is the TTF from Google Fonts** (`google/fonts`, `ofl/instrumentsans/`, the
   variable `InstrumentSans[wdth,wght].ttf`): Android's `res/font` takes TTF/OTF, not the
   web's WOFF2. Its `OFL.txt` goes with it (`app/src/main/assets/licenses/`).

## Global constraints

- The web app doesn't change (only `/api/feed`'s JSON gains fields); its tests stay green.
  Web-only deploy, as steps 6 and 7.
- New `/api/feed` fields are additions: the app already ignores unknown keys, so the old
  app keeps working against the new server (deploy first, then the app).
- Every visible text in `strings.xml`; counts are `<plurals>` (`feed_to_decide`:
  "%d to decide"; `saved_count`: "%d job" / "%d jobs", as `en.toml`).
- Colours only through `MaterialTheme.colorScheme` or `JobFinderTheme.colors`, never a
  `Color(0x…)` in a screen. Numbers from the tokens: card padding 24 dp, radius 24 dp,
  border 1 dp `outlineVariant`; chips radius 8 dp; top bar 64 dp; touch targets ≥ 48 dp.
- The swipe (step 9) works as before: same thresholds, same tests.
- Checks: app `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest
  assembleDebug` → `BUILD SUCCESSFUL`; this repo's five checks.

## Review focus

1. **A long title or three long tasks push the salary off the card** → Task 5: the head,
   title and foot are fixed; only the tasks give way (whole tasks), requirements drop
   whole under 480 dp; previews at font scale 2 and a short card; phone check 2.
2. **The count goes wrong after a decision, an Undo or a refresh** → Task 3: count =
   `jobs.size + more`, with tests (decide, undo, refresh, capped feed).
3. **Light theme unreadable somewhere** (a colour left on a Material default that is
   only right in dark) → Task 2: previews of every screen in both themes; phone check in
   both.
4. **Back from Saved leaves the app, or a second tap stacks two Saved** → Task 3:
   `openSaved()` tests (from Feed, twice, from Saved).
5. **An ad with no AI read yet** (no tasks, requirements "Not stated") → Task 1 and 5: a
   test row without tasks; a preview card without tasks.

---

### Task 1 (server): `/api/feed` sends the card's fields

**Files:**
- Modify: `src/job_finder/web/api.py` (`FeedRowOut`, `FeedOut`, `FactOut`, `feed_out`, `job_out`)
- Test: `tests/test_api.py`

**Interfaces:**
- Produces (JSON, all additions):
  ```python
  class FactOut(BaseModel):
      icon: str   # new: "location_on", "home_work", "schedule", "public" (display.Fact.icon)
      text: str
      warn: bool

  class FeedRowOut(BaseModel):      # the existing five fields, then:
      company: str | None
      posted: str | None            # card_info().posted: "Today", "2 days ago"
      facts: list[FactOut]          # card_info().facts
      tasks: list[str]              # card_info().tasks (at most TASKS_ON_CARD); [] before the AI read
      requirements: list[RequirementOut]  # card_info().requirements
      salary_lines: list[str]       # salary_lines(card.salary): the card foot's lines

  class FeedOut(BaseModel):         # the existing three fields, then:
      to_decide: int                # len(result.visible), before the cap; 0 with no profile
  ```
  `row_info(job, …).card` is already a `CardInfo`, so `feed_out` reads it there.

- [x] **Step 1:** tests: `test_a_row_has_exactly_the_apps_fields` gains the six fields
  (made-up job: no AI read, so `tasks == []`, `posted is None`, requirements' texts from
  the card); new `test_a_row_with_tasks_sends_at_most_three` (four key tasks → three);
  `test_to_decide_counts_past_the_cap` (cap monkeypatched to 1, two jobs → one row,
  `to_decide == 2`); `test_no_feed_is_empty` asserts `to_decide == 0`;
  `test_job_out_has_the_detail_fields` expects `icon` in each fact.
- [x] **Step 2:** `uv run pytest tests/test_api.py` → the new asserts FAIL.
- [x] **Step 3:** the fields in `api.py`.
- [x] **Step 4:** the five checks; commit `feat(api): the card's fields in /api/feed`, push.
- [x] **Step 5 (Asus): deploy, web-only** (`docs/plan-deploy-asus.md`: pull, tests,
  restart `job-finder-web`); note the rollback target. Then (WSL) curl `/api/feed` over
  the tailnet and check a row has `facts` and the answer `to_decide`.

### Task 2 (app): colours, font, type

New ideas: a Material 3 `ColorScheme` (≈ a WPF `ResourceDictionary` of named brushes,
swapped whole for dark or light); `CompositionLocal` (≈ a WPF inherited dependency
property: a value set high in the tree that every child can read without passing it);
`Typography` and a bundled font (≈ a `FontFamily` resource in XAML).

**Files (app repo):**
- Modify: `…/ui/theme/Color.kt`, `…/ui/theme/Theme.kt`, `…/ui/theme/Type.kt`
- Create: `…/ui/theme/JobFinderColors.kt`, `res/font/instrument_sans.ttf`,
  `assets/licenses/OFL.txt`

**Interfaces:**
- Produces:
  ```kotlin
  // Theme.kt
  @Composable fun JobFinderTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit)
  object JobFinderTheme { val colors: JobFinderColors @Composable get() }

  // JobFinderColors.kt: what Material 3 has no slot for
  @Immutable data class JobFinderColors(val warningContainer: Color, val onWarningContainer: Color)

  // Type.kt: the numbers' styles (weight 650, width 87.5, tabular figures)
  object JobFinderType { fun score(size: TextUnit): TextStyle; val salary: TextStyle }
  ```
- The token → slot map (both themes, values from `app.css` `:root` and `[data-theme=light]`):

  | Web token | Material 3 slot |
  |---|---|
  | `surface` | `background`, `surface` |
  | `surface-card` | `surfaceContainerLow` (cards, list rows) |
  | `surface-bar` | `surfaceContainer` (decision bar; the top bar is `surface`, as the web's) |
  | `surface-high` | `surfaceContainerHigh` (chips, the switch's chosen half) |
  | `ink` / `ink-muted` | `onBackground`, `onSurface` / `onSurfaceVariant` |
  | `outline` / `hairline` | `outline` / `outlineVariant` |
  | `primary`, `on-primary`, `primary-container`, `on-primary-container` | the same names |
  | `pass`, `pass-container`, `on-pass-container` | `tertiary`, `tertiaryContainer`, `onTertiaryContainer` (`onTertiary` = `pass-container`) |
  | `error`, `error-container`, `on-error-container` | the same names (`onError` = `error-container`) |
  | `scrim` | `scrim` |
  | `warning-container`, `on-warning-container` | `JobFinderColors` |

- Type, from `tokens.json` (Instrument Sans; weights through `FontVariation.weight`):
  `titleLarge` 22/28 600 (top bar, detail title), `titleMedium` 21/27 600 (card title),
  `titleSmall` 16/22 600 (row titles, detail headings), `bodyLarge` 15/22 400,
  `bodyMedium` 14/20 400, `labelLarge` 15/20 600 (buttons), `labelSmall` 12/16 600.
  Scores: `JobFinderType.score(30.sp)` on the card, `22.sp` in List, `44.sp` in the
  detail; the salary figure 24/28 (`JobFinderType.salary`).

- [x] **Step 1 (Claude Code):** the font and licence, colours, `JobFinderColors`, type;
  `dynamicColor` and the template's purple colours removed; the screens' hard-coded
  styles moved onto the theme (`ScoreText` uses the score style; cards and rows use
  `surfaceContainerLow` with a 1 dp `outlineVariant` border, no shadow: "nothing else
  casts a shadow" except the dragged card). Previews of Feed, Saved and detail in both
  themes.
- [x] **Step 2:** the checks → `BUILD SUCCESSFUL`.
- [x] **Step 3 (Android Studio, phone over USB): Run ▶.** The web's blue and orange,
  the font; switch the phone to light (Settings → Display → Dark theme off): readable
  everywhere, then back.
- [x] **Step 4:** commit `feat: the web's colours and font`.

### Task 3 (app): top bars, no bottom bar, the count, Saved's stage chips

New ideas: `TopAppBar` and per-screen `Scaffold` (≈ a WPF `DockPanel` with the bar docked
on top); `<plurals>` (≈ choosing "1 job" / "2 jobs" yourself in C#, done by Android per
language).

**Files (app repo):**
- Modify: `…/navigation/AppNav.kt`, `…/navigation/Keys.kt`, `…/navigation/KeysTest.kt`,
  `…/ui/feed/FeedScreen.kt`, `…/ui/feed/FeedRoute.kt`, `…/ui/feed/FeedUiState.kt`,
  `…/ui/feed/FeedViewModel.kt`, `…/data/network/FeedDto.kt`, `…/data/FeedRepository.kt`,
  `…/ui/saved/SavedScreen.kt`, `…/ui/saved/SavedRow.kt`, `res/values/strings.xml`
- Delete: `…/navigation/TabBar.kt`, `ic_feed.xml` (if nothing else uses it)
- Test: `KeysTest.kt`, `FeedViewModelTest.kt` / `FeedDecisionsTest.kt`, `FeedRepositoryTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  // Keys.kt (replaces openTab and currentTab)
  /** Puts Saved on top of the Feed, unless it is already on top. */
  fun MutableList<NavKey>.openSaved()

  // FeedDto: @SerialName("to_decide") val toDecide: Int = 0   (default: an old server)
  // model/Feed.kt: data class Feed(val jobs: List<Job>, val more: Int)
  // FeedRepository: suspend fun feed(sort: String = "score"): Feed   (was List<Job>);
  //   more = toDecide − jobs.size, never below 0
  // FeedUiState.Ready gains `more: Int`; fun FeedUiState.Ready.toDecide(): Int = jobs.size + more
  ```
  `FeedScreen` loses `header`; the Feed's `TopAppBar` shows `feed_to_decide` only when
  `Ready`. Saved's count: `saved_count` with the loaded rows' size.
- Saved's stage, as the web's `.saved-stage`: "Applied 21 Oct" in a chip (radius 8 dp,
  `surfaceContainerHigh`, `labelSmall`, a `check_circle` icon in `primary`); "Ad closed"
  in a chip on `JobFinderTheme.colors.warningContainer`.
- [x] **Step 1:** tests: `openSaved` from `[Feed]` → `[Feed, Saved]`; twice → still
  `[Feed, Saved]`; from `[Feed, Job]` → `[Feed, Saved]`. `toDecide()`: a capped load
  (3 rows, `to_decide` 5) → 5; after a decision → 4; after its Undo → 5; a refresh takes
  the server's new number. The DTO parses `to_decide`, and its absence as 0.
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; previews (Feed, Saved with each stage, both themes).
- [x] **Step 4:** the checks; phone check: the bars, the count drops on a decision and
  comes back on Undo, Saved and Back, the chips; system Back from Saved goes to the Feed.
- [x] **Step 5:** commit `feat: the web's top bars and Saved's stage chips`.

### Task 4 (app): `wholeItemsThatFit()` (your function)

New ideas: none new in Kotlin; a loop with a running total, and a pure rule the custom
layout (Task 5) only asks.

**Files (app repo):**
- Create: `…/ui/feed/Fitting.kt`
- Test: `app/src/test/…/ui/feed/FittingTest.kt`

**Interfaces:**
- Produces:
  ```kotlin
  /**
   * How many of [heights] (pixels, in order) fit one under the other in [available]
   * pixels, with [gap] pixels between two neighbours (not before the first, not after the
   * last). Only whole items count: the first one that doesn't fit ends the count.
   */
  fun wholeItemsThatFit(heights: List<Int>, gap: Int, available: Int): Int
  ```
- [x] **Step 1 (Claude Code):** the stub (`TODO()`) and tests: no items → 0; all fit;
  exactly fits (`[10, 10]`, gap 4, available 24 → 2); one pixel short (23 → 1); the first
  is too tall → 0, even if a later one is small (`[50, 5]`, available 20 → 0);
  `available` 0 → 0.
- [x] **Step 2:** FAIL (`NotImplementedError`).
- [x] **Step 3: the author writes the body** (5–8 lines). Hints for a beginner:
  - `var used = 0` makes a number you can change later (`val` can't change).
  - `for ((index, height) in heights.withIndex()) { … }` walks the list and gives each
    item's position too: index 0 is the first item.
  - The gap only comes before an item that isn't the first: `val needed = if (index == 0)
    height else gap + height`.
  - `if (used + needed > available) return index` stops at the first item that doesn't
    fit; `index` is then exactly how many fitted before it. After the loop, all fitted:
    `return heights.size`.
- [x] **Step 4:** PASS; Claude reads it and suggests (not makes) changes.
- [x] **Step 5:** the checks; commit `feat: wholeItemsThatFit() (written by the author)`.

### Task 5 (app): the card's richer front

New ideas: a custom `Layout` (≈ overriding `MeasureOverride` and `ArrangeOverride` in a
WPF `Panel`: measure the children, then place them); `BoxWithConstraints` (the room you
were given, known while composing).

**Files (app repo):**
- Modify: `…/model/Job.kt`, `…/data/network/FeedDto.kt`, `…/data/FeedRepository.kt`,
  `…/data/SampleJobs.kt`, `…/ui/feed/JobCard.kt`, `res/values/strings.xml`
- Create: `…/model/Fact.kt` (`Fact(icon: String, text: String, warn: Boolean)`,
  `Requirement(label: String, text: String)`), `…/ui/feed/FactTags.kt`,
  `…/ui/feed/WholeItems.kt`, drawables `ic_location_on`, `ic_home_work`, `ic_schedule`,
  `ic_public`
- Test: `FeedRepositoryTest.kt`, `FeedApiTest.kt` (the new JSON fields)

**Interfaces:**
- Consumes: Task 1's JSON, `wholeItemsThatFit()` (Task 4).
- Produces:
  ```kotlin
  // Job gains: company: String?, posted: String?, facts: List<Fact>, tasks: List<String>,
  //            requirements: List<Requirement>, salaryLines: List<String>
  // (defaults = empty, so the List rows and tests that build a Job stay short)

  /** Shows as many whole [content] children as fit, top to bottom, [gap] apart. */
  @Composable fun WholeItems(gap: Dp, modifier: Modifier = Modifier, content: @Composable () -> Unit)

  /** The fact tags; an icon name the app doesn't know shows the tag without an icon. */
  @Composable fun FactTags(facts: List<Fact>, modifier: Modifier = Modifier)
  ```
- The card, top to bottom, as `_card.html`: head (score left, `posted` right; the drag
  intent replaces `posted` while dragging, as on the web); title (`titleMedium`) and
  company (`bodyLarge`, `onSurfaceVariant`); fact tags (a `FlowRow`, radius 8 dp, a warn
  tag on `warningContainer`); tasks in `WholeItems` (each at most 2 lines, a bullet;
  `Modifier.weight(1f, fill = false)` so it takes only the room left); requirements
  ("REQUIREMENTS" label, then label/text rows, one line each, ellipsis), dropped whole
  when the card is under 480 dp tall; foot (a hairline on top, the salary lines: the
  first in the salary style, the rest `bodyMedium`). Gaps 16 dp, padding 24 dp.
- [x] **Step 1:** tests: the repository maps every new field; `FeedApiTest` parses a
  row with facts, tasks and requirements.
- [x] **Step 2:** FAIL.
- [x] **Step 3:** the code; previews: a full card, one with no tasks (no AI read), a
  long title at font scale 2, a short card (400 dp), both themes.
- [x] **Step 4:** the checks.
- [x] **Step 5 (Android Studio, phone over USB, Tailscale on): Run ▶.** Check:
  1. Cards show the posted date, company, fact tags, tasks, requirements and the salary,
     as the web card does for the same job (open the web on the PC to compare).
  2. A job with a long title: the salary stays at the bottom; tasks show whole or not at
     all, never cut in half.
  3. Swiping, the buttons, a tap for the detail, Undo: as before.
  4. List view and the detail look right in both themes.
- [x] **Step 6:** the checks; `git grep -n "ts\.net"`; commit `feat: the card's richer
  front`, push.

### Task 6: wrap up in this repo

- [x] **Step 1:** fill in the Log below.
- [x] **Step 2:** `docs/history.md` entry (newest first, with the deploy and its rollback
  target); in `docs/plan-android-app.md` mark 10a done; add `wholeItemsThatFit()` to
  "Written by me" in `CLAUDE.md` (if the author wrote it).
- [x] **Step 3:** the five checks; commit `docs: Android step 10a done`, push. Offer the
  "where we are" note, then remind `/clear`.

## Not in this step (10b and later)

- Filters, Me, the run status line and banners, the Filters icon and Me button in the
  Feed's bar, the Dark | Light choice, Cards | List kept after the app closes (10b).
- List's sort chips and the salary box above the List (the web's `.jf-chips`,
  `.list-box`): later, with List's sorts in the app.
- Steps 6–8's minors (their Logs), unless one bites while trying this step.

## Log (filled in while doing the step)

- Deploy (Task 1 Step 5): 2026-10-27, web-only, `767a246`; 999 tests passed on the Asus;
  `job-finder-web` active after the restart. Rollback target: `e6371fe`. curl (WSL):
  `/api/feed` → `to_decide` 76, rows with `facts` (with icons), `tasks`, `requirements`,
  `posted`, `salary_lines`.
- Phone check (Task 5 Step 5): 2026-10-27, over USB: checks 1–4 pass ("looks good");
  Tasks 2 and 3 passed their own checks (colours and font in both themes; checks 1–6).
- Other findings:
  - Task 2: the screens already read colours and type from the theme, so the change sat
    in `ui/theme/`. Variable font: `InstrumentSans[wdth,wght].ttf` (axes wdth 75–100, wght
    400–700) from `google/fonts`; scores at weight 650, width 87.5. Row meta lines moved to
    `bodyMedium` (the web's 14/20), detail headings to `titleSmall`. App commit `4b3cb38`.
  - Task 3: `TopBar` shared in `ui/TopBar.kt`; `AppNav` lost its `Scaffold`, each screen
    has its own (the detail already did). Added `closeSaved()` (Saved's Back pops only
    Saved, as `closeJob()`), with a test. 138 unit tests. App commit `abb51fe`.
  - Task 4: the author asked Claude to write `wholeItemsThatFit()`, so it is not in
    "Written by me". App commit `2ea120c`.
  - Task 5: `Fact` and `Requirement` already existed (the detail), so `Fact` and `FactDto`
    gained `icon` (default `""`) instead of a new `model/Fact.kt`; the card's sample data
    is in `JobCard`'s previews. Icons from Material Symbols Rounded (viewport 960, moved
    down by a group). 146 unit tests. App commit `923f6b7`.
  - Final review (a fresh reviewer): three important findings, fixed in `05eecb5` and
    checked on the phone: (1) the tasks shared the free room 50/50 with the spacer, so
    tasks dropped out with room left and the salary floated up (now the foot sits outside
    the weighted body); (2) `WholeItems` measured each task inside the room left, so a
    two-line task squeezed to one passed as fitting (now measured unbounded); (3) the
    snackbar's Undo was Material purple (`inverse*` colours set). No UI test for these
    (Compose UI tests come in step 11). Minors left for later: a second tap on Saved's
    button reloads Saved (return early when on top); an old server with no salary leaves
    the foot empty (moot: the server is deployed); the requirements' 480 dp test uses the
    card's outer height (the web's uses the content box, ~48 dp less); a 16 dp gap stays
    when tasks exist but none fit.
  - App commits `4b3cb38`..`05eecb5`. Server commit `767a246`.
