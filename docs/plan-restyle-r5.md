# Restyle R5: List mode, sorting and the view switch — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the Feed gets a remembered **Cards | List** switch; List shows every job to decide
as a row that compares (sort chips, salary box, salary bar, tags) and opens the same detail.

**Architecture:** everything is rendered on the server, as R1–R4 are: `display.py` turns a
`FeedJob` into the row's words and numbers, `app.py` picks the view (cookie or `?view=`)
and the sort (`?sort=`), the templates draw it. JS only sets the view cookie and opens the
detail; `detail.js` already decides, undoes and counts for any `[data-posting-id]`.

**Tech stack:** FastAPI + Jinja2, plain JS, `app.css`; pytest + BeautifulSoup.

**Spec:** `docs/plan-restyle.md`, decision 7 and the R5 section (approved 2026-10-23).
Mockup: `.superpowers/brainstorm/*/content/list-sort-v2.html` (git-ignored, phones 1 and 2).

## Global constraints

- Web-only: no migration, no schema change, no new dependency, no AI cost.
- Every word in `web/strings/en.toml`; `test_strings.py` fails on a missing or unused key.
- Every icon in `static/fonts/icons.txt` (`style`, `view_list` are there; add none).
- Scores and weights with a real minus (`signed()`); money through `huf()` / `_amount()`.
- `web` never imports `enrich`, `pipeline` or `extract.ai` (`test_web.py` enforces it).
- CSS/JS links through `static_url()`. `offline.html` is unchanged, so `sw.js`'s `CACHE`
  stays.
- The five checks before every commit (CLAUDE.md).

## Review focus

1. **A list with 0 or 1 salaries:** no salary box, no bars, no crash. → Task 2 test
   `test_salary_summary_needs_two`.
2. **Every job has the same salary** (range of zero width): the bar must not divide by zero.
   → Task 2 test `test_bar_with_a_zero_range`.
3. **Undo in List** puts the row back where it was, and the count goes back up. → Task 4,
   phone check (the JS path has no browser test).
4. **`?sort=` without `?view=list` and no cookie:** Cards, the sort ignored, no chips.
   → Task 3 test `test_cards_ignore_sort`.
5. **More than 100 jobs, sorted by salary:** the top 100 *by salary*, not the first 100 by
   score re-sorted. → Task 3 test `test_list_sorts_before_the_cap`.

---

### Task 1: `comparable_salary()` — your function

**Files:**
- Modify: `src/job_finder/web/display.py` (after `salary_view()`)
- Test: `tests/test_display.py`

**Interfaces:**
- Produces: `ComparableSalary(low: int, high: int)` (frozen dataclass, Ft per month,
  gross or treated as gross); `comparable_salary(view: JobView, employment: Sequence[str]
  = ()) -> ComparableSalary | None`.

- [ ] **Step 1: Ask the user their two choices** (decision 7): the net → gross factor (or
  none), and whether the AI's numbers (no gross/net) count as gross. Write them into the
  docstring.
- [ ] **Step 2: Write the tests**, `test_comparable_salary_*`, with `feed_job()` and the
  `card_text_parses_as` / `hourly` helpers already in the file:
  - monthly gross card 600 000–700 000 → `ComparableSalary(600_000, 700_000)`;
  - hourly full-time 2 200 → `(387_000, 387_000)` (the same rounding as `_per_month`);
  - hourly part-time, or both / neither → `None`;
  - AI `salary_period="year"` 7 200 000 → `(600_000, 600_000)`;
  - AI `salary_period="unknown"` → `None`;
  - no salary, and unparsed card text → `None`;
  - net card 400 000 and AI month 500 000: the values the user's two choices give.
- [ ] **Step 3: Prepare the stub**: dataclass, signature, docstring, body `raise
  NotImplementedError`. Run `uv run pytest tests/test_display.py -k comparable -v`:
  expected FAIL (NotImplementedError).
- [ ] **Step 4: The user writes the body** (5–15 lines). Same precedence as
  `salary_view()`: the card's text first, then the AI's numbers. Reuse
  `parse_card_salary()`, `_hours_per_month()`, `_per_month()`.
- [ ] **Step 5: Run the tests**: PASS. Five checks. Commit `feat(web): comparable_salary()
  for List (written by the user)`.

### Task 2: the row, the salary box and the sorts in `display.py`

**Files:**
- Modify: `src/job_finder/web/display.py`, `src/job_finder/web/strings/en.toml`
- Test: `tests/test_display.py`

**Interfaces:**
- Consumes: `comparable_salary()` (Task 1); `card_info()`, `posted_age()`, `_experience()`,
  `ad_age()`; `Preference`, `Languages` from `rank/prefs.py`.
- Produces:
  ```python
  SORTS = ("score", "salary", "newest", "experience")  # the chips' order; "score" default

  def sort_jobs(jobs: Sequence[FeedJob], sort: str) -> list[FeedJob]: ...
  # stable (ties keep rank order); unplaceable last; an unknown sort → rank order

  @dataclass(frozen=True)
  class SalarySummary:
      low: int; high: int; middle: int       # Ft; middle = median of the rows' middles
      text: str                              # "450k – 800k Ft · middle 540k"

  def salary_summary(jobs: Sequence[FeedJob]) -> SalarySummary | None:  # None under 2

  @dataclass(frozen=True)
  class RowTag:
      icon: str; text: str; warn: bool = False

  @dataclass(frozen=True)
  class RowInfo:
      card: CardInfo                         # title, company, score, sign, salary…
      meta: str                              # "Minta Kft. · Budaörs · Hybrid"
      bar: tuple[float, float] | None        # (left %, width %) on the box's range
      middle: float | None                   # the tick, % on the same range
      note: str | None                       # the hourly estimate, or the net note
      tags: tuple[RowTag, ...]                  # experience, each language, age

  def row_info(job: FeedJob, summary: SalarySummary | None,
               prefs: Sequence[Preference]) -> RowInfo: ...
  ```
- Sort keys (decision 7): salary = `-(low + high) / 2` of `comparable_salary()`; newest =
  `ad_age()` days (no `today`/`first_seen` → last); experience = 0 for `entry_level_ok` or
  0 years, else `min_years_experience`, unknown → last.
- Bar: `left = (low - box.low) / span * 100`, `width = max((high - low) / span * 100, 3)`;
  with `span == 0` the bar is `(0, 100)` and the tick at 50. `None` without a comparable
  salary or without a summary.
- Box text: thousands rounded half up, `huf(n) + "k"` ("1 300k").
- Language tag warn: the ranker's own test (`ranker.py`, `Languages`): not in `allowed` and
  (`required` or not `required_only`), for any **enabled** `language` rule; no such rule →
  never warn.
- Note: `SalaryView.estimate` for an hourly job; `t("list.net_note")` ("Net: worth more
  than it looks") when the card's parsed basis is `"net"`; else `None`.
- Strings (new `[list]` table, only the ones Python uses, so `test_strings.py` stays
  green): `box_range` "{low} – {high} Ft · middle {middle}", `net_note` "Net: worth more
  than it looks".

- [ ] **Step 1: Write the failing tests**: `test_sort_salary_high_first_none_last`,
  `test_sort_ties_keep_rank_order`, `test_sort_newest_youngest_first`,
  `test_sort_less_experience_unknown_last`, `test_sort_unknown_value_is_rank_order`,
  `test_salary_summary_range_and_median` (three jobs 450k, 540k, 800k → `text == "450k –
  800k Ft · middle 540k"` with no-break spaces as `huf()` writes them),
  `test_salary_summary_needs_two`, `test_bar_position` (520k on 450–800 → left 20.0),
  `test_bar_with_a_zero_range`, `test_row_note_hourly_and_net`,
  `test_row_language_tag_warns_only_outside_the_rule`, `test_row_tags_order`
  (experience, languages, age). Run them: FAIL (names not defined).
- [ ] **Step 2: Implement** the interfaces above.
- [ ] **Step 3: Run** `uv run pytest tests/test_display.py tests/test_strings.py -v`: PASS.
  Five checks. Commit `feat(web): List rows, salary box and sorts`.

### Task 3: the view, the sort and the List page

**Files:**
- Modify: `src/job_finder/web/app.py`, `templates/feed.html`, `templates/_card.html`,
  `templates/_job.html`, `static/app.css`, `web/strings/en.toml`
- Create: `templates/_row.html`
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: Task 2's `SORTS`, `sort_jobs`, `salary_summary`, `row_info`.
- Produces: `VIEW_COOKIE = "jf_view"`, `VIEWS = ("cards", "list")`, `FEED_LIST = 100` in
  `app.py`; `feed_now()` also returns the enabled prefs (`tuple[FeedResult,
  list[Preference]] | None`). Page context: `view`, `sort`, `rows` (list of `(FeedJob,
  RowInfo)`), `summary`, `capped: bool`. Markup hooks for Task 4: the switch links carry
  `data-view-choice="cards|list"`; each row is `<li class="jf-row" data-posting-id=…
  tabindex="0" aria-haspopup="dialog">` with the same `<template class="job-detail">` as
  `_card.html`; the list is `<ul class="jf-list">`.

- View: `?view=` if valid, else the cookie if valid, else `cards`. Sort: `?sort=` if in
  `SORTS`, else `score`; only in List. List: `sort_jobs(result.visible, sort)[:FEED_LIST]`.
- `feed.html`: the switch row (`<div class="feed-view"><nav class="jf-switch"
  aria-label=…>` two links `/?view=cards`, `/?view=list`, the current one
  `aria-current="page"`) under the top bar, before the run line (move `{% block status %}`
  after it, or render the row in a block `base.html` places above the status). Then **one**
  branch: Cards as today, or List: chips (`<nav class="jf-chips">` links
  `/?view=list&sort=…`, current `aria-current="true"`), the box, the `<ul>`, the capped
  line, and `_detail_view.html`. No decision bar in List. The empty Feed is the same in both.
- The detail `<template>`: move it from `_card.html` into a macro in `_job.html`
  (`job_detail(c, d)`) so `_card.html` and `_row.html` share it.
- `app.css`: `.feed-view`, `.jf-switch a` (as `button`, with `[aria-current]` as
  `[aria-pressed="true"]`), `.jf-chips`/`.jf-chip` (from `bundle.css`, `a` and
  `[aria-current]`), `.jf-list`/`.jf-row` (from `bundle.css`), `.list-box`, `.row-bar`
  (track, fill, tick), `.row-tags`, `.row-tag--warn`. Values from the mockup.
- Strings the templates use: `[list]` `box_title` "Salaries in this list", `sort_label`
  "Sort", `sort.score` "Score", `sort.salary` "Salary", `sort.newest` "Newest",
  `sort.experience` "Less experience", `capped` "Showing the first {n}"; `[nav]` `view`
  "View", `cards` "Cards", `list` "List".

- [ ] **Step 1: Write the failing tests** (`test_web.py`, with `make_db` / `one_job_db` /
  `extracted`): `test_feed_cards_without_a_cookie`, `test_feed_list_with_the_cookie`
  (rows, no `.jf-stack`, no `.jf-decide` outside the dialog), `test_view_query_overrides_
  the_cookie`, `test_bad_view_is_cards`, `test_switch_marks_the_current_view`,
  `test_list_caps_at_100_with_the_line`, `test_list_rows_in_rank_order`,
  `test_list_every_row_has_its_detail`, `test_list_row_has_no_swipe_hooks` (no `.jf-card`,
  not inside `.jf-stack`), `test_list_sort_chips_mark_the_current`, `test_bad_sort_is_
  score`, `test_cards_ignore_sort`, `test_list_sorts_before_the_cap` (101 jobs, the
  best-paid one ranked last → it is in the list sorted by salary), `test_list_shows_the_
  salary_box_and_bars`. Run: FAIL.
- [ ] **Step 2: Implement** `app.py`, the templates and `app.css` as above.
- [ ] **Step 3: Run** `uv run pytest tests/test_web.py tests/test_strings.py tests/
  test_display.py -v`: PASS. Five checks. Commit `feat(web): List mode with sorting,
  and the Cards | List switch`.

### Task 4: the scripts

**Files:**
- Rename: `static/theme.js` → `static/prefs.js` (`me.html`, `app.py` comment,
  `test_web.py` lines 401 and 984)
- Create: `static/list.js`
- Modify: `static/detail.js`, `templates/feed.html` (script tags)
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: Task 3's hooks (`data-view-choice`, `.jf-row[data-posting-id]`); `jfFeed.open()`.

- `prefs.js`: the theme code as it is, plus: a click on `[data-view-choice]` sets
  `jf_view=<choice>; Path=/; SameSite=Strict; Max-Age=<a year>` and lets the link go on.
  Loaded by `me.html` and `feed.html`.
- `list.js`: a click on a row → `jfFeed.open(row)` (Enter/Space already open it in
  `detail.js`). Loaded only in List.
- `detail.js`: the done line follows "any job left" (a card in the stack **or** a row in
  the list), not `top()` alone, so List doesn't show "Done" at once; the header comment says
  rows count too.

- [ ] **Step 1: Write the failing tests**: `test_feed_and_me_load_prefs_js` (replaces
  the `theme.js` assertion at line 401; line 984's `("/me", "theme.js")` becomes
  `prefs.js`, plus `("/", "prefs.js")`), `test_list_loads_list_js_and_cards_do_not`.
  Run: FAIL.
- [ ] **Step 2: Implement.** Run the `node --check` loop and `uv run pytest`: PASS. Five
  checks. Commit `feat(web): prefs.js remembers the view; list.js opens a row`.

### Task 5: phone check, deploy, docs

- [ ] **Step 1:** Deploy as `docs/plan-restyle.md` "Deploy and rollback" says (write down
  the rollback hash).
- [ ] **Step 2: Phone check** (the user): the switch row and its memory across a reload;
  each sort; the box and bars with real salaries; a tap opens the detail; deciding removes
  the row and lowers the count; **Undo** brings the row back in place; an orange language
  tag only where the profile's rule would hide or push it down; Cards unchanged; light theme.
- [ ] **Step 3: Docs:** R5 *Done* line in `docs/plan-restyle.md` (with anything changed on
  the phone), `docs/history.md` (deploy and rollback target), the "Where we are" offer.
  Commit, push; then `/graphify . --update`.
