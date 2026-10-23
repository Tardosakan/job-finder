# Restyle of the phone app — Plan

Date: 2026-10-22 · Spec: `docs/design/README.md` (approved 2026-10-22), the design system in
`docs/design/design-system/` and the canvas in `docs/design/mockups/Main.dc.html`.
Priority 4 of `docs/roadmap.md` §8.

**Goal:** the real app looks and behaves like the approved mockups, for the screens whose
backend exists today: Feed (Cards and List), job detail, Saved (list only), Me (theme only)
and a read-only Filters. The Hidden tab goes. Shipped in seven small phases, each deployed
and checked on the phone on its own.

**Not in this plan** (no backend yet): onboarding, master CV, the Saved job's application
steps, CV/letter states, editing filters, profiles. Their components still go into the
design system (R0) so the later phases find them there.

**Every phase is web-only:** no migration, no schema change, no unit file change, no new
dependency, no AI cost. So every deploy is the same short block and every rollback is a
`git checkout` (below); the DB never needs restoring.

## Decisions

### 1. Filters: read-only now, together with removing Hidden

Worth it now. The Hidden tab is today's only check on the phone that a hide rule isn't
hiding too much (the run #14 tuning found exactly that kind of rule). Removing it without
the per-rule counts the design promised would leave a gap. A read-only Filters screen needs
no new write route and no new CSRF surface, and the count function it needs is the one the
editable version will need later. So Filters (read-only) and the removal of Hidden ship in
the **same** phase (R3), and nothing is ever without a replacement.

What read-only shows (the mockup's sections that map to today's generic preference list):

- A banner: "12 jobs hidden right now" (= `len(result.hidden)`), "A job can be hidden by more
  than one rule."
- **Job types:** the enabled role families as tags, and the `role_family_other` rule with
  its effect and count.
- **Rules:** every other preference, one line each: its label, its effect (`Hides`, `+3`,
  `−2`, `−1 per 30 days`), and for a hide rule "Hides 9 jobs". Switched-off rules sit in a
  "Switched off" group and say "Would hide 4 jobs".
- A note at the bottom: "To change a rule, edit `my-preferences.toml` on the Asus and run
  `job-finder prefs import`."

No switches, no Save: a disabled switch looks broken, so off rules are a group, not a state.
The mockup's Place / Salary / Work mode / Ad age forms wait for the editable version (they
need a mapping from form fields to preferences that doesn't exist). Place lives in
`sources.toml`, not the DB, so it isn't shown.

Counting: a job counts for every hide rule that matches it, over the feed's undecided,
listed jobs (`result.visible + result.hidden`, already without a running run's postings).
A switched-off rule is evaluated as if on. New `rank/filters.py`: `hide_counts(jobs, prefs)
→ dict[pref_id, int]`, through a public wrapper over `ranker._reason()` (it doesn't check
`enabled`; the wanted role families come from the enabled prefs, as in `rank()`).

### 2. Theme and view mode: cookies the page sets, the server reads

`jf_theme` (`dark` | `light`, default dark) and `jf_view` (`cards` | `list`, default cards)
are set by JS (`document.cookie`, `Path=/; SameSite=Strict; Max-Age=1 year`) and read by
the server, which renders `<html data-theme="…">` and the chosen Feed view. So there is no
flash of the wrong theme or view on load, and no inline script is needed. A GET never sets
them; unknown values fall back to the default. They authenticate nothing (the Tailscale
header does), so they add no CSRF surface. `?view=list` on `/` overrides the cookie, so the
switch also works without JS. `<meta name="theme-color">` follows the theme; JS updates it
on a switch.

### 3. One strings catalogue

`src/job_finder/web/strings/en.toml`, keyed as the design README says (`feed.empty.title`).
`web/strings.py` loads it once (stdlib `tomllib`) and gives:

- `t(key, **vars)`: `str.format` placeholders (`"{count} to decide"`);
- `tn(key, n, **vars)`: plurals as `key.one` / `key.other` (Hungarian later needs only
  `other`, the same function works);
- `js_strings()`: the `js.*` subtree, which `base.html` puts in
  `<script type="application/json" id="jf-strings">` for the scripts to read.

Everything the app itself says moves there: templates, JS messages, `HTTPException` details
the JS shows ("This job is no longer listed"), and `display.py`'s labels ("On site",
"Beginners welcome", requirement labels). Ad text stays as written. Python callers keep
plain strings, so `display.py`'s tests keep their expected text.

### 4. Fonts and icons served from `web/static/fonts/`

The web unit has no outbound network, and the phone must make no outside requests.

- **Instrument Sans**, variable (weight and width), woff2, `latin` + `latin-ext` (ő and ű
  are in `latin-ext`), with its OFL licence file.
- **Material Symbols Rounded** subset: weight 400, opsz 24, `FILL` 0..1 kept (filled tab
  icons and the heart), only the icons in `fonts/icons.txt`, with its Apache-2.0 licence.
  Google Fonts' `css2?family=Material+Symbols+Rounded:…&icon_names=…` returns exactly such
  a subset. Ligatures as in `bundle.css` (`<span class="jf-icon">favorite</span>`),
  `font-display: block` so a word never flashes in place of an icon.
- Fetched **once on the dev PC** and committed; `fonts/README.md` holds the exact URLs and
  says: add an icon → add it to `icons.txt`, fetch again, give the file a new name
  (`symbols-v2.woff2`). The names carry the version because CSS `url()`s don't go through
  `static_url()`.

### 5. The salary: parsed, one figure when min = max — **your function**

Today `salary_line()` prints the card's text word for word ("Br. 600e - 700e Ft havi bér"),
which puts `Br.`/`Nettó`/`600e` in the English UI and can show "600e - 600e". The design
wants an amount and a basis line: `600 000 – 700 000 Ft` / "Gross per month".

Split in two:

- **`parse_card_salary(text) -> CardSalary | None`** in `display.py`, **written by you**:
  turns the card's Hungarian text into numbers. Prepared with signature, docstring and the
  test cases; you fill the body.
  ```python
  @dataclass(frozen=True)
  class CardSalary:
      low: int                                  # Ft
      high: int                                 # == low for one figure
      basis: Literal["gross", "net"] | None     # Br. / Nettó
      per: Literal["month", "hour"] | None      # "havi" / "Ft/óra"

  def parse_card_salary(text: str) -> CardSalary | None:
      """The card's salary text as numbers; None when it doesn't read as a salary."""
  ```
  Cases from the fixtures: `"Br. 600e - 700e Ft havi bér"` → 600 000–700 000, gross, month ·
  `"Nettó 350e Ft havi bér"` → 350 000 both ends, net, month · `"Br. 2 200 Ft/óra bér"` →
  2 200, gross, hour · `"430,5e"` style decimals → 430 500 · `"Br. 600e - 600e Ft havi bér"`
  → one figure. The choices are yours: the `e` multiplier with a decimal comma, a hyphen
  or an en dash between the ends, low > high (swap or give up?), and what counts as "doesn't
  read" (another currency, "Megegyezés szerint"…). `None` is always safe: the text is then
  shown as written, with the basis "As the ad says".
- **`salary_view(view) -> SalaryView(amount, basis, short)`**, written by me: the same
  precedence as your `salary_line()` (card first, then the AI's numbers with "From the ad
  text, gross or net not stated", then "Salary not posted"), formatting through one
  `_amount(low, high)` so **both paths** show one figure when the ends are equal, a no-break
  space every three digits and an en dash in ranges. `short` is List's form ("650 000 Ft
  gross"). `salary_line()` goes; its tests move to `salary_view()`.

### 6. Smaller rules from the design system

- Scores with a real minus (U+2212): `display.signed()`, used for the score and every weight.
- "Why this score" needs each reason's text and weight apart: `DetailInfo.reasons` becomes
  `(text, weight, sign)` built from `Reason.points`/`Reason.text`, not `str(reason)`.
- The card's posted age ("Today", "2 days ago", "3 months ago") comes from `ad_age()`, the
  same date the age penalty trusts, so a guessed-year card date never shows as a real age.
- The next run time in the empty Feed ("Next run tomorrow at 07:00") comes from one
  constant `COLLECT_AT = "07:00"`; `test_deploy.py` checks the timer's `OnCalendar` says the
  same.
- The drag tilt is capped at 3° (today `dx / 20` degrees, unbounded).

### 7. List compares the jobs Cards shows one by one (decided 2026-10-23)

Cards and List don't do the same job twice. Cards judges each job on its own, without the
ranking in view; List shows the whole batch so jobs can be compared (a salary means more
next to six others), and a long batch doesn't wear down the later jobs the way swiping
does. Every job in List has already passed the profile's rules; List only **sorts**, it
never hides a job and never changes a preference. Mockup: `.superpowers/brainstorm/`
(git-ignored), `list-sort-v2.html` phones 1 and 2.

- **Sort chips** (one on at a time): **Score** (default) · **Salary** · **Newest** ·
  **Less experience**. Links `/?view=list&sort=salary`, so they work without JS; the sort
  lives in the address only, never in a cookie, and Cards ignores it. A bad value → Score.
  Ties always fall back to rank order. A job the sort can't place goes last: no comparable
  salary, or unknown experience.
  - **Salary:** by `comparable_salary()` (below), high to low.
  - **Newest:** by `ad_age()`'s days (the age the card shows), youngest first; `ad_age()`
    always has an answer (it falls back to the first-seen day).
  - **Less experience:** `entry_level_ok` or 0 years first, then by `min_years_experience`.
- **Salary box** above the rows: "Salaries in this list · 450k – 800k Ft · middle 540k",
  from the comparable salaries of the rows shown (the middle is the median), with a legend
  bar. Left out when fewer than two rows have one.
- **Salary bar** on each row with a comparable salary: a grey track for the box's range,
  the job's own range (or one point) in blue, a tick at the middle. Not a slider: nothing
  to drag. No bar without a comparable salary or without the box.
- **Row notes**, only where the bare figure would mislead: an hourly job shows its monthly
  estimate (`SalaryView.estimate`, "≈ 510 000 Ft/mo"); a net salary says so ("Net: worth
  more than it looks").
- **Row tags**, small and grey: experience asked, each language asked (orange when the
  profile's enabled `language` rule doesn't allow it; grey when there's no such rule), and
  the ad's age (`posted_age()`).
- **Not in R5:** quick filters (tried in the mockup, dropped: List sorts, the profile
  filters) and **Compare two jobs**, which moves to the Application tracker
  (`docs/roadmap.md`, item 11) where two interviews make it a real choice.

**`comparable_salary(view) -> ComparableSalary | None` in `display.py`, written by you.**
One number to sort and draw by: a monthly gross figure in Ft, low and high.
```python
@dataclass(frozen=True)
class ComparableSalary:
    low: int    # Ft per month, gross (or treated as gross)
    high: int   # == low for one figure

def comparable_salary(view: JobView) -> ComparableSalary | None:
    """The job's pay as monthly gross Ft, to compare in List; None when it can't be."""
```
Prepared with the signature, docstring and test cases; the choices are yours: a net figure
→ gross (Hungary: net is 66.5 % of gross, 81.5 % under 25, so which factor, or none and
just the note?); an hourly figure → monthly only where `salary_view()` gives an estimate
(full-time), else `None`?; a yearly figure ÷ 12; the AI's numbers, which don't say gross
or net (treated as gross?). The sort key of a range is its middle, `(low + high) / 2`
(my call).

## Phases

Each phase: one commit (or a few), all checks clean (`pytest`, `ruff check`, `ruff format
--check`, `pyright`, the `node --check` loop), pushed, deployed, checked on the phone.

### R0 — Design-system additions (repo only, nothing deployed)

The eight pieces that exist only in `docs/design/mockups/prototype.css`: **hide-rule count,
checkbox, switch, removable chip, list item, progress, application steps, CV paper.**

- **Phone:** nothing.
- **Files:** `docs/design/design-system/components/<Name>/README.md` + `preview.html` for
  each, `components/bundle.css` (their `jf-*` classes over the tokens), `tokens.json` if a
  piece needs a token, `design-system/README.md` (the icon list gains `dark_mode`,
  `light_mode`, `description`, `upload_file`, `check`, `edit`), `Salary/README.md` (points
  at `parse_card_salary()`). `mockups/prototype.css` then keeps only screen layout
  (`app-*`); `mockups/ds/jobfinder/` re-copied.
- **Tests:** none (docs). Open each `preview.html` in both themes.
- **Deploy:** none. Republishing the design-system artifact is optional (you decide).

### R1 — Strings catalogue, the salary, the minus sign

- **Phone:** the same screens with the same words, except: salary as `600 000 – 700 000 Ft
  · Gross per month` (one line in the old layout), one figure when the ends are equal,
  negative scores with a real minus.
- **Files:** new `web/strings/en.toml`, `web/strings.py`; `web/app.py` (Jinja globals `t`,
  `tn`, `js_strings`; error details through `t`); `web/display.py` (labels through `t`,
  `CardSalary`, your `parse_card_salary()`, `salary_view()`, `signed()`); every template;
  `static/swipe.js`, `static/saved.js` (messages from `#jf-strings`).
- **Tests:** new `tests/test_strings.py`: every key used in templates, JS and Python exists
  in `en.toml`; no key is unused; a template has no bare words outside tags and `{{ }}`/
  `{% %}` (catches a string left behind); `tn` picks `one`/`other`. `test_display.py`:
  your parse cases (above) + `salary_view()` for card, AI, equal ends, no salary, unparsed
  text; `signed(-4) == "−4"`. `test_web.py`: updated expected salary and score text.
- **You write:** `parse_card_salary()` (5–15 lines).

### R2 — New skin and shell, Me with the theme switch

- **Phone:** dark by default, Instrument Sans, Material icons; a top app bar on every
  screen; the run status as one quiet line ("Today 07:00, 14 new jobs") or a banner for a
  warning, a failure or a run still going; the navigation bar **Feed · Saved · Hidden · Me**
  (Hidden stays one phase longer); a **Me** screen with Appearance: Dark / Light. Feed
  cards and Saved keep their layout under the new colours and type. The offline page is
  dark too.
- **Files:** `static/app.css` rewritten from `bundle.css` (tokens per theme on
  `[data-theme]`); new `static/fonts/` (two woff2, `icons.txt`, licences, `README.md`);
  new `static/theme.js`; `templates/base.html` (`data-theme`, top bar block, run status,
  nav bar, `#jf-strings`); new `templates/me.html`, route `GET /me`; `_last_run()` →
  `run_status()` (time words, `new_postings`, level); `offline.html` (inline dark tokens,
  system font) + `sw.js` `CACHE = "offline-v2"`; `manifest.webmanifest` colours.
- **Tests:** theme cookie → `data-theme` (dark without a cookie, light with one, dark for a
  bad value); `/me` behind the login check; run status words for today / an older day /
  failed / running; **no outside URL** in any template, CSS or JS (`http://`, `https://`,
  `//fonts.`); every icon name used is in `icons.txt` and every font `url()` in `app.css`
  exists; the existing offline and service-worker tests with the new cache name.
- *Done 2026-10-23.* Also: the round buttons and the detail view use icons instead of
  ✕ ♥ ↶; the run status shows on every tab but Me, and the feed's own "run still going"
  note became the status banner; a `running` run past the feed's 2-hour guard shows as
  "stopped without finishing". Not checked in a browser on the dev PC (no Chromium there).

### R3 — Filters (read-only), Hidden removed

- **Phone:** the Hidden tab is gone; the bar is **Feed · Saved · Me**. Filters opens from
  the `tune` button in the Feed's top bar, from Me, and from the empty Feed ("That's all for
  today · Your filters hide 12 of today's jobs · Next run tomorrow at 07:00 · **Check
  filters**"). Filters shows the total, the job types and every rule with its count, off
  rules grouped. The detail view loses its Rescue mode.
- **Files:** new `rank/filters.py` (`hide_counts()`), a public `rule_reason()` in
  `rank/ranker.py`; `web/app.py` (`GET /filters`, `/hidden` removed); new
  `templates/filters.html`; `templates/hidden.html` deleted; `base.html`, `feed.html`,
  `_card.html`, `_detail_view.html` (no `can_pass`, no hide reasons); `static/swipe.js`
  (`canPass` and the hint gone); `display.py` (`CardInfo.hide_reasons` gone, a
  `filter_lines()` for the rule labels and effects); `COLLECT_AT`.
- **Tests:** new `tests/test_filters.py`: a job hidden by two rules counts for both; an off
  rule's "would hide" count; role-family-other counted; running-run postings and decided
  jobs not counted. `test_web.py`: `/filters` lists every rule with its count; `/hidden`
  → 404; the nav has three tabs; the empty Feed links to Filters and states the next run;
  the Hidden-tab tests go (their rescue/snapshot path is the ordinary like, still tested).
  `test_deploy.py`: `COLLECT_AT` matches the timer.
- **Note:** a wrongly hidden job can no longer be rescued from the phone; `job-finder
  ranked --hidden` shows them (small open item 2: it should print the reasons too, a good
  companion fix).
- *Done 2026-10-23.* Also: Filters has a back arrow to Feed and keeps the nav bar; the
  empty Feed leaves out "Your filters hide…" when nothing is hidden and says "today at
  07:00" before the timer, "tomorrow" after; `POST /decisions` still takes a hidden job
  (no button sends one now). Small open item 2 was already done (`ranked --hidden` prints
  the reasons). Checked against a copy of the dev DB: `/filters` in 0.3 s.

### R4 — Cards and the job detail

- **Phone:** the card as designed: head row with the score and the posted age (the intent
  word "Interested" / "Not for me" takes its place while dragging, with the border in the
  matching colour), title, company, three fact tags with icons (an orange `public` tag for
  a remote job with no region), up to three key tasks, the salary as amount + basis, then
  "Details". The next card peeks behind. The round buttons become the **decision bar**
  under the card: **Not for me** · Undo · **Interested**, in words. Under "Feed": "24 to
  decide", going down with each decision. Tap → full-screen detail: back / site / open in
  the top bar, **the score large in the header** with "Match score, posted 2 days ago",
  then Key tasks, Requirements, **Why this score** with the weights in a right-hand column
  and the total, "Open on profession.hu", and the same decision bar at the bottom. With
  reduced motion: fade, no tilt or fly-out.
- **Salary, hourly jobs** (card and detail; from the card or from the AI's numbers with
  `salary_period = "hour"`): the hourly figure is the main salary, big, with its basis on
  the same line ("2 200 Ft · Gross/hr"); at the end of that line, smaller, the monthly
  estimate "≈ 387 000 Ft/mo". The estimate is hourly × hours per month, rounded to the
  nearest thousand, both ends of a range (≈ 387 000 – 458 000 Ft/mo):
  - **full-time** (the ad states "Teljes munkaidő" only): × 176 (22 days × 8 hours), one
    constant `HOURS_PER_MONTH = 176` in `display.py`;
  - **part-time**: × the ad's weekly hours × 4.4 (176 / 40, so 40 hours a week gives the
    full-time figure) when the weekly hours are known, otherwise **no monthly figure**;
  - both or neither stated: no monthly figure (we can't tell which applies).
  The weekly hours aren't read today (`Facts` has no such field), so until a
  `weekly_hours` fact exists every part-time hourly job shows the hourly figure alone.
  Adding it is a prompt change, not part of this web-only phase: a new optional `Facts`
  field (default `None`, so old facts still load), a `PROMPT_VERSION` bump, a re-read and a
  fact check (CLAUDE.md, "Changing the extraction prompt"); listed in `docs/roadmap.md` §8,
  "Small open items". `SalaryView` gains `estimate: str | None`; List's `short` stays the
  hourly figure ("2 200 Ft/hr gross"). Strings go in `web/strings/en.toml`, none in code
  or templates: `salary.per_hour.gross` = "Gross/hr", `.net` = "Net/hr", `.unknown` =
  "Per hour" (replacing the `salary.basis.*_hour` keys on the hourly line) and
  `salary.month_estimate` = "≈ {amount}/mo"; `test_strings.py` already fails on a key
  that's missing or unused.
- **Files:** `templates/_card.html`, `_detail_view.html`, `feed.html`; `display.py`
  (`CardInfo`: sign, posted age, facts with icons, tasks, `SalaryView`; `DetailInfo`:
  reasons as text/weight/sign); `static/swipe.js` split into `detail.js` (dialog, decide,
  undo, the count; shared with List in R5) and `swipe.js` (drag only); `app.css`.
- **Tests:** `test_display.py`: posted age words from `ad_age()` (today, yesterday, days,
  months, a guessed-year date not used), facts with icons and the warn tag, reasons with
  weights summing to the score; the hourly salary: full-time 2 200 Ft → "≈ 387 000 Ft/mo",
  a range gives a range, part-time without weekly hours / both / neither → no estimate,
  a monthly salary → no estimate. `test_web.py`: card markup has score/age/facts/salary in
  that order and no absolutely placed score; decision bar labels in words; detail has the
  score in its header and a total row; count line = `len(result.visible)`.
- **Changed on the phone check (2026-10-23):** no "Details" hint on the card; the card
  also shows Requirements (Experience, Languages, Education, one line each) to fill its
  empty space the same way on every card; no tab bar (Saved and Me in the top bar, run
  problems on Me), see `docs/design/README.md`.
- **Afterwards:** a good moment for the README's phone screenshot (invented or blurred ads,
  no tailnet name).

### R5 — List mode and the view switch

- **Phone:** the **Cards | List** switch (`jf-switch`, `style` / `view_list` icons) on its
  own row under the Feed's top bar, above the run line; remembered (`jf_view`). The top bar
  stays Saved · Filters · Me. List: the sort chips, the salary box, then every job to
  decide as a compact row: score column, title, company · place · work mode, short salary
  with its bar, a note where needed, the tags (decision 7). Scrolling, no swipe. A tap
  opens the same detail view; deciding there removes the row and lowers the count (the
  salary box stays as loaded until the next page load, my call). The decision bar shows
  only in Cards and the detail view.
- **Files:** `web/app.py` (`/` reads `jf_view`, `?view=` and `?sort=`; `FEED_LIST = 100`,
  a line "Showing the first 100" past that; the sort applies before the cap);
  `web/display.py` (`ComparableSalary`, your `comparable_salary()`, a `RowInfo` /
  `row_info()` for the row's text, bar position, note and tags, a `salary_summary()` for
  the box, the sort keys); `feed.html` (the switch row; two branches, never both); new
  `templates/_row.html` (row + its detail in a `<template>`); new `static/list.js`;
  `static/theme.js` → `prefs.js` (both cookies); `web/strings/en.toml`; `app.css` (the
  switch row, `jf-chips`, `jf-list`, `jf-row` from `bundle.css`, the bar and the tags).
- **Tests:** `/` without a cookie → Cards; with `jf_view=list` → rows and no stack; `?view=`
  overrides; a bad value → Cards; List caps at 100 with the line; rows in rank order;
  every row's detail present; a row has no swipe hooks. Sorting: each sort's order, ties
  in rank order, unplaceable jobs last; a bad `sort` → Score; Cards ignores `sort`; the
  chip for the current sort has `aria-current="true"` (the chips are links). `test_display.py`: your
  `comparable_salary()` cases (monthly gross, a range, net, hourly full-time, hourly
  part-time, yearly, AI numbers, no salary); the salary box's range and median, left out
  under two salaries; the bar's position; the language tag orange only outside the
  language rule, grey without one.
- **You write:** `comparable_salary()` (5–15 lines).
- **Tasks:** `docs/plan-restyle-r5.md`.
- *Done 2026-10-23.* Also, from the review and the phone check: an Undo bar sticks to the
  bottom of List (the dialog's Undo was out of reach); the Cards page never scrolls; the
  ranking about 6x faster on the Asus; versioned static files kept for good; page changes
  keep the top bar still (view transitions). See `docs/history.md`. Deferred minors: a
  row vanishes without a fade, focus goes to the page top after a decision, a row isn't
  announced as openable, the middle tick hides under the fill, equal salaries fill every
  bar. Not redone in the web app: the native app comes next (`docs/roadmap.md` §8).

### R6 — Saved as a list

*Done and deployed 2026-10-23 (`748dcd1`, `docs/history.md`).*

- **Phone:** Saved has a top bar ("Saved · 7 jobs") and one list group: score (from the
  swipe), title, company · saved date, and a stage line: "Applied 21 Oct" (`check_circle`),
  "Ad closed", or a **Mark applied** text button. A tap on the row opens the ad on its site
  (`open_in_new`), since the application screen comes later. Empty: "Nothing saved yet ·
  Jobs you mark Interested appear here."
- **Files:** `db/decisions.py` (`saved_jobs()` also selects `d.score`), `templates/
  saved.html`, `static/saved.js`, `app.css`.
- **Tests:** rows newest first with the snapshot score and its sign; applied / closed /
  open stage lines; Mark applied still posts JSON and the row turns into "Applied today";
  the empty state.

## Deploy and rollback (every phase R1–R6)

Any time of day: only `job-finder-web` restarts, the timers and the DB are untouched.

```
$ cd /srv/job-finder
$ git rev-parse --short HEAD                     # write it down: the rollback target
$ git pull && uv sync --frozen && uv run --frozen pytest -q | tail -1
$ sudo systemctl restart job-finder-web
$ systemctl status job-finder-web --no-pager | head -5
```

**Phone:** close the app from recents and open it again. `static_url()` gives every changed
CSS/JS file a new URL, so no old script survives; after R2 the service worker installs
`offline-v2` on that visit. Check the phase's "Phone" list, then turn the Asus's web
service off for a moment (`sudo systemctl stop job-finder-web`) to see the offline page,
and start it again.

**Rollback:**
```
$ cd /srv/job-finder
$ git checkout <the commit you wrote down> && uv sync --frozen
$ sudo systemctl restart job-finder-web
```
Swipes made on the new code stay valid (same tables, same columns). Before the next
deploy, `git checkout main` so `git pull` works again. Rolling back past R2 leaves the
phone with the `offline-v2` cache; harmless, the old worker replaces it on its next visit.

## Later

- Editable Filters (switches, job types, the Place/Salary/Ad age forms) and a way to rescue
  a wrongly hidden job from Filters.
- The Saved job's application screen (steps, CV, letter) with phases 10–11.
- Hungarian: `hu.toml` and a language choice on Me.
