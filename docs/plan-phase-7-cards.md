# Card Redesign and Detail View (Phase 7, card content) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan slice by slice. Steps use checkbox (`- [x]`) syntax for tracking.

Date: 2026-10-19 · Requested by the user (replaces phase 7 decision 20, "card content deferred"). Decisions marked *(Claude's call)* were proposed by Claude and accepted. Everything else is the user's.

**Goal:** The swipe card shows the six things that decide "worth a look?" at a glance. A tap (not a drag) opens an in-app detail view with tasks, requirements, posted date, the full score breakdown and the profession.hu link.

**Architecture:** No migration, no new table, no AI call, no new write route. Everything shown already sits in the `FeedJob` (`row`, `view`, `ranking`) that `ranked_jobs()` returns. A new pure module `web/display.py` turns one `FeedJob` into display strings, so the templates only print and the rules are unit-tested without HTTP. The detail view is rendered **into the feed page** (one hidden block per card) and shown in a `<dialog>`: opening it needs no request, and Undo keeps working.

---

## 1. Which fields exist (checked in the dev PC's DB copy, 103 postings, prompt `extract-v4`)

| Wanted | Where it is | Filled | Missing → how we'd get it |
|---|---|---|---|
| Position name | `postings.title` (card) | 103/103 | — |
| Company | `postings.company` (card), AI never needed | ~all | — |
| Location | `Facts.places` (AI → ad address → card, `_with_gaps_filled`) | 102/103 | — |
| Work mode | `Facts.work_mode` (AI, card "Hibrid •" as fallback) | ✓ | `unknown` → "Work mode not stated" |
| **Employment type** | **Card only**: `postings.employment` holds "Teljes munkaidő" / "Részmunkaidő". **Not** in `Facts`. JSON-LD `employmentType` gives only "Alkalmazotti jogviszony" (contract type), not hours. | 91/103 | The 12 without it: their card list is empty, JSON-LD has nothing and **the ad text never says** (regex over all 12 texts: 0 hits for teljes/részmunkaidő, full/part-time, "napi N óra"). A prompt change would only teach the AI to guess. → Show "Hours not stated". **No prompt change.** |
| **Salary** | Card `postings.salary`, verbatim, e.g. `Br. 600e - 700e Ft havi bér` (keeps gross/net). AI `Facts.salary_min_huf/max_huf/period`. | Card 19/103. AI v4 adds it for ads whose text names pay but card doesn't (1 case: "havi bruttó 1 000 000 Ft"). | AI v4 **misses** the salary on 11 ads where the card has it, and drops Br./Nettó. → Card text first, AI only as fallback, marked "(from the ad text)". **No prompt change needed for display.** |
| Key tasks | `Facts.key_tasks` (≤ 5) | every AI extraction | Card-only jobs have none → "Ad not read yet: card facts only". |
| Languages | `Facts.languages` (language, level, required) | ✓ | — |
| Experience | `Facts.min_years_experience`, `entry_level_ok`, card `experience` text | ✓ | — |
| Degree | `Facts.education_required` / `education_preferred` | ✓ (often `unknown`) | `unknown` → "not stated" |
| Required skills | `Facts.skills_required` (AI; card tags as fallback) | ✓ | — |
| Posted date | `postings.posted_on` (card), else `posted_text` | 103/103 | — |
| Score + all reasons | `Ranking.score`, `Ranking.reasons` | ✓ | — |
| Ad link | `postings.url` | ✓ | — |

**Result: nothing is missing that we could get.** Employment type is the only field not in `Facts`; it comes from the card deterministically, and where the card lacks it, so does the ad.

*Caveat:* the dev DB is a stale copy. Optional check on the Asus before go (read-only):

```bash
$ cd /srv/job-finder && uv run python -c "import sqlite3; c=sqlite3.connect('file:data/job-finder.db?mode=ro', uri=True); print(c.execute(\"select count(*), sum(salary is not null), sum(employment='[]') from postings where duplicate_of is null\").fetchone())"
```

---

## 2. Decisions and reasons

| # | Topic | Decision | Reason |
|---|---|---|---|
| 1 | Card front | Title · company · place · work mode · employment type · salary or "Salary not posted". Score small in the top-right corner. **No reasons on the front.** | The user's list. Reasons move to the detail view. |
| 2 | Hidden tab front | Same front **plus one line with the hide reason(s)**. *(Claude's call)* | The Hidden tab exists to spot wrong hide rules (phase 7 decision 17). The "why" must not need a tap. |
| 3 | Salary rule | Card text verbatim → else AI numbers formatted `1 000 000 Ft / month (from the ad text)` (ranges `650 000 – 800 000 Ft`, `/ hour`, `/ year`) → else **"Salary not posted"**. *(order: Claude's call, from the data above)* | The card text is exact and says gross or net. The AI misses card salaries and drops gross/net. |
| 4 | Employment rule | From card `employment`: "Teljes munkaidő" → **Full-time**, "Részmunkaidő" → **Part-time**, both → "Full-time or part-time", neither → "Hours not stated". | Deterministic and the only source. |
| 5 | Work mode labels | `onsite` → On site, `hybrid` → Hybrid, `remote` → Remote, `unknown` → "Work mode not stated". | — |
| 6 | Detail view: where | Rendered **into the feed/Hidden page**, one hidden `<section>` per card, shown in one `<dialog>` on tap. Not a separate `/jobs/{id}` page. *(Claude's call)* | Instant (no request on a phone on mobile data), Undo state survives (it lives in page JS), and the ranking shown is the very one the feed computed. Cost: ~30 small blocks of extra HTML. |
| 7 | Detail contents | Header (same lines as the front), **Key tasks**, **Requirements** (experience, languages with level and required/advantage, education required/preferred, required skills from `Facts.skills_required`), **Posted**, **Score** with **every** reason (`str(Reason)`) and the `card facts` marker, **Open on profession.hu ↗** (`target="_blank" rel="noopener noreferrer"`). | The user's list. The marker tells a thin card-only score from a real one. |
| 8 | Ad link while swiping | The link is in the detail view only, never on the card. This **changes phase 7 decision 9** ("ads are opened from Saved, never while swiping"). | The user asked for it. A tap is a deliberate step, so plain swiping stays quick. |
| 9 | Swiping from the detail view | **Yes, with buttons, not gestures:** ✕ Not for me · ♥ Interested (Hidden tab: ♥ Rescue only) · Close. A button closes the dialog and runs the same `decide()` on that card, so the server snapshot and Undo work as before. *(Claude's call)* | The detail view scrolls vertically; a horizontal drag inside scrolling text fights with scrolling and text selection. Buttons can't misfire. |
| 10 | Tap vs drag | A tap = pointer released having moved < 10 px in both directions within 500 ms. Anything else stays a drag (spring back or swipe). Only the top card opens. Cards are also `role="button" tabindex="0"`, Enter opens. *(Claude's call)* | A small wobble while tapping must not count as a drag, and a slow, deliberate drag must never open the detail. |
| 11 | Closing | Close button, tap outside, Esc, and the Android back gesture (Chrome closes a modal `<dialog>` on back). Verified on the phone in the deploy check; if back leaves the app instead, add a `history.pushState` entry when opening. | Back must close the view, not leave the app. |
| 12 | Saved tab | **Unchanged** in this plan. | Saved rows are decisions with a stored snapshot, not `FeedJob`s; it already links to the ad. A detail view there can come later. |
| 13 | Static files after deploy | `app.css` / `swipe.js` links get `?v=<first 8 hex of the file's SHA-256>`, computed once at app start. *(Claude's call)* | Without it the phone's browser may keep the old `swipe.js` (no tap handling) with the new HTML after a deploy. `sw.js` and `/offline` are untouched, so its `CACHE` needs no bump. |

---

## 3. Global constraints (unchanged from phase 7)

- Test-first. Every slice ends with `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright` and the `node --check` loop clean; then a summary to the user **before** the commit.
- The web app still never imports `enrich`, `pipeline`, `extract.ai` (`test_web_never_imports_costly_modules`); `web/display.py` imports only `rank`/`extract.facts` models.
- GETs never write (`test_get_routes_do_not_write` covers the feed with detail blocks too).
- No real ads in tests: factories only.

## 4. File structure

```
src/job_finder/web/display.py          # CardInfo/DetailInfo from a FeedJob (new)
src/job_finder/web/app.py              # display() as Jinja global, static ?v= (modify)
src/job_finder/web/templates/_card.html   # new front + hidden detail block (modify)
src/job_finder/web/templates/feed.html, hidden.html   # the <dialog> (modify)
src/job_finder/web/templates/base.html    # versioned css/js links (modify)
src/job_finder/web/static/swipe.js     # tap → open, dialog buttons (modify)
src/job_finder/web/static/app.css      # card front, corner score, dialog (modify)
tests/test_display.py (new), tests/test_web.py (modify)
docs/plan-phase-7.md, CLAUDE.md        # decisions 9 and 20 updated (modify)
```

---

## Slice 1: `web/display.py`, the display rules

- [x] Tests first (`tests/test_display.py`, using `factories` rows + `job_view` + `rank`):
  - `test_salary_card_text_wins` (card text and AI numbers → card text verbatim)
  - `test_salary_from_ai_when_card_has_none` (`1 000 000 Ft / month (from the ad text)`), `test_salary_ai_range_hourly`
  - `test_salary_not_posted`
  - `test_employment_full_time`, `..._part_time`, `..._both`, `..._not_stated`
  - `test_work_mode_labels` (incl. unknown)
  - `test_place_settlements_then_counties` (moves the rule out of `_card.html`)
  - `test_requirements_lines`: experience ("At least 2 years" / "Beginners welcome" / card text / "not stated"), languages ("English: intermediate, required" / "German: advantage"), education ("Degree required", "Secondary required, degree an advantage", "not stated"), skills ("Skills: Windows, Active Directory", none → no line)
  - `test_key_tasks_empty_for_card_facts`
- [x] `display.py`: `@dataclass(frozen=True) class CardInfo` (`title, company, place, work_mode, employment, salary, score, hide_reasons`) and `DetailInfo` (`key_tasks, requirements, posted, reasons, facts_source, url`); `card_info(job: FeedJob) -> CardInfo`, `detail_info(job) -> DetailInfo`.
- [x] **The user writes `salary_line()`** (like `mismatches()`): Claude writes its tests first, then a stub with a TODO and a plain-words explanation with a C# comparison, and builds everything else around it. The salary tests stay red until the user fills it in; the other slices don't depend on its output.
- [x] Commit: `feat(web): display rules for the card and the detail view`.

## Slice 2: New card front

*As built:* the detail block's markup and its tests landed here too (removing the reasons from the front would otherwise break the old tests until Slice 3); Slice 3 became the tap and dialog JS only.

- [x] Tests (`test_web.py`): `test_card_front_shows_six_fields` (title, company, place, "Hybrid", "Full-time", card salary text), `test_card_front_salary_not_posted`, `test_card_front_has_no_reasons_list`, `test_hidden_card_front_shows_hide_reason`.
- [x] `_card.html` front from `CardInfo`; score as a small corner badge; CSS.
- [x] Commit: `feat(web): card front with salary, hours and work mode`.

## Slice 3: Detail view

- [x] Tests: `test_detail_block_has_tasks_requirements_posted` , `test_detail_lists_every_reason` (a job with 5 reasons → all 5, not 3), `test_detail_links_to_ad` (href = `postings.url`, `rel="noopener noreferrer"`), `test_detail_card_facts_marker`, `test_hidden_detail_has_rescue_but_no_pass`, and `test_get_routes_do_not_write` still green.
- [x] `_card.html`: `<section class="detail" hidden>` per card; `feed.html`/`hidden.html`: one `<dialog class="detail-view">` with Close, ✕, ♥ (Hidden: Rescue).
- [x] `swipe.js`: in `end`, a tap (decision 10) copies the card's detail into the dialog and calls `showModal()`; dialog buttons call `dialog.close()` then `decide(card, swipe)`; backdrop tap closes. Enter on a focused card opens.
- [x] CSS: dialog full width on the phone, scrollable body, buttons sticky at the bottom.
- [ ] Manual check on the dev PC (`job-finder web` + a header-adding proxy or Chrome device mode): tap opens, small wobble opens, drag swipes, drag from inside the dialog does nothing, Undo after a detail swipe restores the card.
- [x] Commit: `feat(web): tap a card for its details`.

## Slice 4: Versioned static links, docs

- [x] Test `test_static_links_are_versioned`: `/` contains `/static/app.css?v=` and `/static/swipe.js?v=` with the file's hash; the versioned URL still serves the file (200).
- [x] `create_app`: hash `app.css`, `swipe.js`, `saved.js` once; Jinja global `static_url(name)`.
- [x] Update `docs/plan-phase-7.md` decisions 9, 20 and 23, and `CLAUDE.md` ("`_card.html` is v1" → the new card and the detail view).
- [x] Commit: `feat(web): versioned static links` and `docs: card redesign done`.

---

## Deploy on the Asus (code only: no migration, no unit change) — done 2026-10-20

Any time outside 06:25–07:40 (the collect run). Log in first, `git pull` uses the deploy key in `~/.ssh`:

```bash
$ cd /srv/job-finder && git pull && uv sync --frozen && uv run pytest -q | tail -1
$ sudo systemctl restart job-finder-web
$ systemctl status job-finder-web --no-pager | head -5        # active (running)
```

On the phone: open the app, pull to refresh once. Check: the new front, tap opens the detail, Android back closes it, the profession.hu link opens, a swipe from the detail then Undo brings the card back. Unit files and `sw.js` are unchanged, so no `daemon-reload` and no new service worker.

**Done:** deployed with phase 8a step 1 (2026-10-20); on the phone, tap opens the detail view and swiping still works.

---

## Later (not in this plan)

- **Salary estimate** from the median of posted salaries for similar jobs in the user's DB. Needs a **deterministic parser for the card salary string** first (`Br.`/`Nettó`, `600e`, `1,3M`, `havi`/`Ft/óra`): the AI numbers miss 11 of ~20 card salaries and drop gross/net, and a median must never mix gross with net or hourly with monthly. "Similar" also needs defining (job type? title terms? county?).
- Detail view on the Saved tab, from the stored snapshot.
- "Student job" on the front (card "Diákmunka" or `Facts.student_job`), if it matters for the ranking you want.
