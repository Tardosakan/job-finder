# The web's Saved and Applied, List's undo message, an added job's detail — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3, step 3 of the iPhone design: the web's Saved page in two groups (Saved,
Applied), List's short "Liked · Undo" message, and a tap on a hand-added job opening its
detail, all as the Android app does them.

**Architecture:** No migration, no API change (`/api/saved` stays as it is; Android groups
on its side). Saved is grouped on the server by a small pure function and the template
draws one headed list per group. List's message lives in `detail.js` (it already owns
Undo). The added job's detail is a new server-rendered page, `GET /saved/job/{posting_id}`,
built from the same `_job.html` pieces as the Feed's dialog.

**Tech Stack:** FastAPI, Jinja2, plain JS, pytest + BeautifulSoup, Playwright 1.65 (e2e,
`page.clock` for the 4 s).

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3 item 3.
Android reference: `docs/plan-android-step-13.md` (Claude's calls 1, 2, 4 and the Log)
and `docs/plan-android-step-18.md` Task 5 (the added row's detail).

## Global Constraints

- Every word comes from both catalogues (`web/strings/en.toml`, `hu.toml`, same keys);
  templates and scripts have no words of their own (`tests/test_strings.py`).
- Every request needs a known `Tailscale-User-Login`, and an account sees only its own
  data; GETs open the DB `query_only`; POSTs are JSON.
- CSS/JS links go through `static_url()`. No new migration.
- The five checks before every commit (`CLAUDE.md`).

## The author's choices (2026-11-17) and Claude's calls

- **Undo on the cards is already done on the web.** The bar under the cards is
  `Not interested | Undo | Interested` (Android copied it from the web's `decide_bar`).
  No work; the Cards view gets **no** message (Android took its own away: it covered Undo).
- **List: a 4 s message, as Android** (the author). After a decision in List, a bar at
  the bottom says "Liked" or "Passed" with Undo, for 4 s; a new decision starts a new 4 s.
  The always-there Undo button goes. With no row left the message stays (nothing else
  offers Undo there). The dialog's own Undo (in its `decide_bar`) is unchanged.
- **Saved's detail: added jobs only, as Android** (the author). A hand-added row opens
  `/saved/job/{posting_id}`; a found job still opens its ad on the site.
- **Saved: two headed groups**, "Saved" (no applied date, the server's order: newest
  decision first) then "Applied" (newest applied first), each heading with its count; an
  empty group is left out. Mark applied reloads the page, so the row moves to Applied
  when the server answers (the browser keeps the scroll position on `location.reload()`).
- **`saved_groups()` is the author's function** ("your function": the signature,
  docstring and tests are prepared; the author writes the body).

## Review Focus

1. **Another account's added job** at `/saved/job/{id}` → 404, never its title. Test in Task 3.
2. **An added job with no link** → its detail has no "Open the ad" button and no
   open-in-new icon (a link to "" would reload the page). Test in Task 3.
3. **Two decisions within 4 s in List** → the message shows the second word and stays
   4 s from the second decision, not the first. Test in Task 2.
4. **The last row decided in List** → the message and its Undo stay; Undo brings the row
   back. Test in Task 2.
5. **A Hungarian account** sees Hungarian group headings and a Hungarian message. Tests in
   Task 1 (headings) and Task 2 (the `[js]` words reach `#jf-strings`).

---

### Task 1: Saved split into Saved and Applied

**Files:**
- Modify: `src/job_finder/web/display.py` (beside `saved_row`, ~line 738)
- Modify: `src/job_finder/web/app.py` (`GET /saved`, ~line 498)
- Modify: `src/job_finder/web/templates/saved.html`
- Modify: `src/job_finder/web/static/saved.js` (Mark applied)
- Modify: `src/job_finder/web/static/app.css` (the group heading)
- Modify: `src/job_finder/web/strings/en.toml`, `hu.toml`
- Test: `tests/test_display.py`, `tests/test_web.py`, `tests/e2e/test_phone.py`

**Interfaces:**
- Produces: `SavedGroup` (frozen dataclass: `name: Literal["saved", "applied"]`,
  `rows: list[sqlite3.Row]`) and
  `saved_groups(rows: Sequence[sqlite3.Row]) -> list[SavedGroup]` in `web/display.py`.
  The `/saved` page context gets `groups=saved_groups(jobs)`; `jobs` stays (the count
  in the top bar, `saved_cvs`).

- [ ] **Step 1: Write the failing tests for `saved_groups`** (`tests/test_display.py`).
Rows come from a tiny in-memory SQLite, so they are real `sqlite3.Row`s:

```python
def _rows(*pairs: tuple[int, str | None]) -> list[sqlite3.Row]:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    union = " UNION ALL ".join("SELECT ? AS decision_id, ? AS applied_at" for _ in pairs)
    return conn.execute(union, [v for pair in pairs for v in pair]).fetchall()

def test_saved_groups_keep_the_servers_order_for_saved():
    groups = saved_groups(_rows((3, None), (2, None), (1, None)))
    assert [(g.name, [r["decision_id"] for r in g.rows]) for g in groups] == [
        ("saved", [3, 2, 1])]

def test_saved_groups_applied_newest_first_after_saved():
    groups = saved_groups(_rows(
        (4, "2026-10-20T09:00:00+02:00"), (3, None), (2, "2026-10-22T09:00:00+02:00")))
    assert [(g.name, [r["decision_id"] for r in g.rows]) for g in groups] == [
        ("saved", [3]), ("applied", [2, 4])]

def test_saved_groups_leave_out_an_empty_group():
    assert [g.name for g in saved_groups(_rows((1, "2026-10-20T09:00:00+02:00")))] == ["applied"]
    assert saved_groups([]) == []
```

- [ ] **Step 2: Run them, expect failures**

Run: `uv run pytest tests/test_display.py -k saved_groups -v`
Expected: FAIL (ImportError: `saved_groups`).

- [ ] **Step 3: Prepare `SavedGroup` and the `saved_groups` signature with its docstring;
the author writes the body.** Docstring: "Saved's two groups: the rows not applied, in
the given order, then the applied ones, newest applied first; an empty group is left
out." (ISO timestamps from one place compare correctly as strings.)

- [ ] **Step 4: Run the Step 1 tests: PASS.**

- [ ] **Step 5: Write the failing page tests** (`tests/test_web.py`):

```python
def test_saved_has_two_headed_groups(tmp_path):
    # make_db with "Open", "Applied early", "Applied late"; like all three;
    # applied_at: posting 2 → 2026-10-20T10:00, posting 3 → 2026-10-22T10:00
    # page: two <section class="saved-group">; their <h2 class="saved-group__title">
    # texts are "Saved 1" and "Applied 2" (get_text(" ", strip=True));
    # the Applied section's rows in order: "Applied late", then "Applied early"

def test_saved_leaves_out_an_empty_group(client):
    # one like, not applied → one .saved-group, its heading "Saved 1"

def test_saved_groups_speak_hungarian(...):
    # the account's language set to "hu" (as the existing Hungarian tests do);
    # one like and one applied → headings "Mentve 1" and "Jelentkeztél 1"
```

Update the tests the grouping moves: `test_saved_stage_lines` (give posting 3 and 4
different `applied_at`, unpack the rows in the new order: Saved [closed, open], then
Applied [newest, older]); delete `test_saved_js_knows_applied_today` (the word goes, see
Step 7).

- [ ] **Step 6: Run them, expect failures.**
Run: `uv run pytest tests/test_web.py -k saved -v` — the new ones FAIL.

- [ ] **Step 7: Implement.**
  - `GET /saved` passes `groups=saved_groups(jobs)`.
  - `saved.html`: the `data-cv-poll` / `data-read-poll` attributes move from the `<ul>` to
    a wrapping `<div class="saved-groups">` (saved.js only looks the attribute up). Per
    group: `<section class="saved-group">`, an `<h2 class="saved-group__title">` with the
    heading word and `<span class="saved-group__count">N</span>`, then its own
    `<ul class="jf-list">` with the rows exactly as now. The empty state is unchanged.
  - Strings, `[saved]`: `group_saved` = "Saved" / "Mentve", `group_applied` = "Applied" /
    "Jelentkeztél". `[js]`: remove `applied_today` (en and hu).
  - `saved.js` Mark applied: on success `location.reload()` (the date check and the
    hand-built stage line go). On failure as now.
  - `app.css`: the heading as a small section label (the `.jf-list` page's existing
    heading style from Me if one fits, else `--ink-muted`, 14 px, `--space-4` above).

- [ ] **Step 8: Write the e2e test** (`tests/e2e/test_phone.py`):

```python
def test_mark_applied_moves_the_row_to_applied(phone: Page) -> None:
    # swipe the top card right; goto /saved; tap "Mark applied";
    # expect the "Applied" section to contain "Linux rendszergazda" and no "Saved" section
```

- [ ] **Step 9: Run** `uv run pytest tests/e2e/test_phone.py -m e2e -v`, then the five
checks. All clean.

- [ ] **Step 10: Commit**

```bash
git add src/job_finder/web/display.py src/job_finder/web/app.py \
  src/job_finder/web/templates/saved.html src/job_finder/web/static/saved.js \
  src/job_finder/web/static/app.css src/job_finder/web/strings/en.toml \
  src/job_finder/web/strings/hu.toml tests/test_display.py tests/test_web.py \
  tests/e2e/test_phone.py
git commit -m "feat: the web's Saved split into Saved and Applied"
```

### Task 2: List's 4 s "Liked · Undo" message

**Files:**
- Modify: `src/job_finder/web/templates/feed.html` (the `.list-undo` bar)
- Modify: `src/job_finder/web/static/detail.js`
- Modify: `src/job_finder/web/static/app.css` (~lines 479–493)
- Modify: `src/job_finder/web/strings/en.toml`, `hu.toml` (`[js]`)
- Test: `tests/test_web.py`, Create: `tests/e2e/test_feed_list.py`

**Interfaces:**
- Consumes: `detail.js`'s `last`, `refresh()`, `decide()`, `undo()` as they are.
- Produces: the List markup below; `jfText("liked")`, `jfText("passed")`.

The bar in List (Cards has none):

```html
<div class="list-undo">
  <p class="swipe-error" role="alert" hidden></p>
  <div class="list-notice" role="status" data-notice hidden>
    <span data-notice-text></span>
    <button type="button" class="jf-btn jf-btn--text" data-undo disabled>{{ icon("undo") }}{{ t("list.undo") }}</button>
  </div>
</div>
```

**Behaviour** (`detail.js`, only when `[data-notice]` exists): `NOTICE_MS = 4000`. After
a save succeeds: the text is `jfText("liked")` or `jfText("passed")`, the notice shows,
the old timer is cleared, and, if a job is still on the page (`main [data-posting-id]`),
a new timer hides it after `NOTICE_MS`. A failed save or a successful Undo hides it at
once (a failed save shows the error line as now). The message's Undo is the existing
`[data-undo]` handler.

- [ ] **Step 1: Write the failing tests.** In `tests/test_web.py`, replace
`test_list_has_undo_and_the_error_line_in_reach` with:

```python
def test_list_has_the_message_bar_in_reach(client):
    soup = feed_soup(client, "?view=list")
    bar = soup.select_one("main .list-undo")
    notice = bar.select_one("[data-notice][role=status]")
    assert notice is not None and notice.has_attr("hidden")
    assert notice.select_one("button[data-undo]").get_text(strip=True).endswith("Undo")
    assert bar.select_one(".swipe-error[role=alert]") is not None
    assert len(soup.select("main .swipe-error")) == 1

def test_cards_have_no_decision_message(client):
    assert feed_soup(client, "?view=cards").select_one("[data-notice]") is None

def test_the_message_words_reach_the_scripts(...):
    # an English page's #jf-strings has "liked": "Liked", "passed": "Passed";
    # a Hungarian account's has "liked": "Elmentve", "passed": "Kihagyva"
```

In `tests/e2e/test_feed_list.py` (`-m e2e`; each test calls `phone.clock.install()`,
then `phone.goto("/?view=list")`; a decision = tap a row, then the dialog's
"Interested" or "Not for me" button, waiting for the POST):

```python
def test_a_decision_says_liked_for_4_s(phone: Page) -> None:
    # decide "like" → [data-notice] visible, text "Liked";
    # clock.run_for(3900) → still visible; run_for(200) → hidden

def test_undo_in_the_message_brings_the_row_back(phone: Page) -> None:
    # decide → tap the message's Undo → the row count is back; the message hidden

def test_a_second_decision_starts_a_new_4_s(phone: Page) -> None:  # Review Focus 3
    # like; run_for(3000); pass the next; run_for(3000) → visible, text "Passed";
    # run_for(1100) → hidden

def test_the_last_row_keeps_the_message(phone: Page) -> None:  # Review Focus 4
    # decide every row; run_for(10_000) → still visible; Undo → one row back
```

- [ ] **Step 2: Run them, expect failures.**
Run: `uv run pytest tests/test_web.py -k "message or notice" -v` and
`uv run pytest tests/e2e/test_feed_list.py -m e2e -v` — FAIL.

- [ ] **Step 3: Implement** the markup, the behaviour above, and the strings:
`[js]` `liked` = "Liked" / "Elmentve", `passed` = "Passed" / "Kihagyva". CSS: the bar
hides when both the notice and the error line are hidden
(`.list-undo:has(.list-notice[hidden]):has(.swipe-error[hidden])`); the old
`[data-undo]:disabled` rules go. The notice looks like Android's snackbar: the inverse
surface and ink tokens if `app.css` has them, else `--ink` on `--surface` reversed;
radius 8 px; the text left, Undo right.

- [ ] **Step 4: Run** the Step 1 tests, then the five checks. All clean.

- [ ] **Step 5: Look at it.** `uv run job-finder web` locally, List: Interested on a row →
"Liked · Undo" for 4 s; two quick decisions; a failed save (stop the server) shows only
the error line. Cards: no message, Undo under the cards as before.

- [ ] **Step 6: Commit**

```bash
git add src/job_finder/web/templates/feed.html src/job_finder/web/static/detail.js \
  src/job_finder/web/static/app.css src/job_finder/web/strings/en.toml \
  src/job_finder/web/strings/hu.toml tests/test_web.py tests/e2e/test_feed_list.py
git commit -m "feat: List says Liked or Passed with Undo for 4 s"
```

### Task 3: a tap on an added job opens its detail

**Files:**
- Modify: `src/job_finder/web/templates/_job.html` (split `job_detail`)
- Create: `src/job_finder/web/templates/saved_job.html`
- Modify: `src/job_finder/web/app.py` (the new route beside `GET /saved`)
- Modify: `src/job_finder/web/templates/saved.html` (the added row's link)
- Modify: `src/job_finder/web/static/app.css` (only if the body needs it as a page)
- Modify: `docs/architecture.md` (the web pages list)
- Test: `tests/test_added_web.py`, `tests/e2e/test_added.py`

**Interfaces:**
- Consumes: `added_job(conn, profile_id, posting_id, prefs, *, now) -> FeedJob | None`
  (`rank/feed.py`; None unless the account owns the posting), `with_distances`,
  `home_of`, `card_info`, `detail_info`, `pay_period`, as `api_job` uses them.
- Produces: `GET /saved/job/{posting_id}` (HTML); the macro
  `detail_body(c, d)` in `_job.html` (the `.jf-detail__body` part), which `job_detail`
  now calls inside its `<template>`.

**Behaviour:**
- `_job.html`: `detail_body(c, d)` is today's `<div class="jf-detail__body">…</div>`;
  the title falls back to `t("saved.added_job")` when `c.title` is empty; the "Open the
  ad" button only `{% if d.url %}`. `job_detail` keeps its header (its open-in-new icon
  also only with a URL) and calls `detail_body`.
- `saved_job.html` extends `base.html`: block `back` → a link to `/saved`
  (`t("nav.back")`), `title` → `d.site`, `actions` → the open-in-new link if `d.url`,
  `status` → empty, `content` → `detail_body(c, d)`. No decide bar.
- The route: `added_job(...)` is None → `HTTPException(404, t("error.job_gone"))`.
- `saved.html`: for `job.added`, the title is
  `<a class="saved-row__link" href="/saved/job/{{ job.posting_id }}">` (same tab, no
  open-in-new icon), whether or not it has a link; a found job's row is unchanged.

- [ ] **Step 1: Write the failing tests** (`tests/test_added_web.py`; `_add` and
`ANNA_JSON` are there; the job's title comes from the worker, so an unread one is
"Added job"):

```python
def test_added_row_links_to_its_detail(client):
    # _add(link="https://example.com/job") → the saved row's .saved-row__link
    # href == f"/saved/job/{posting_id}", no target attribute, no "open_in_new" in the row

def test_added_job_detail_page(client):
    # _add(link="https://example.com/job"); GET /saved/job/{id} → 200;
    # h2.jf-detail__title "Added job"; a[href="/saved"] in the top bar;
    # no [data-decide]; a.detail-link href == "https://example.com/job"

def test_added_job_without_a_link_has_no_open_ad(client):  # Review Focus 2
    # _add() with no link → the page has no .detail-link and no "open_in_new"

def test_added_job_detail_is_per_account(client):  # Review Focus 1
    # _add() as JSON (the author); GET as Anna → 404, and "Added job" not in the body

def test_a_found_job_has_no_saved_detail(client):
    # GET /saved/job/1 (make_db's found posting) → 404
```

In `tests/e2e/test_added.py`:

```python
def test_tap_an_added_job_opens_its_detail(phone: Page) -> None:
    # add a job as test_paste_an_ad_and_it_is_saved does; tap its row →
    # url matches **/saved/job/*, "Added job" visible; the back arrow → **/saved
```

- [ ] **Step 2: Run them, expect failures.**
Run: `uv run pytest tests/test_added_web.py -k "detail or links" -v` — FAIL (404 / old href).

- [ ] **Step 3: Implement** as described above. Then confirm the Feed's dialog still
renders the same (the existing `tests/test_web.py` detail tests stay green).

- [ ] **Step 4: Run** the Step 1 tests, `uv run pytest tests/e2e -m e2e`, then the five
checks. All clean.

- [ ] **Step 5: Look at it.** Locally: add a job, tap its row, scroll the detail on a
phone-sized window (the body scrolls with the page, the top bar stays); back returns to
Saved. A found job's row still opens the ad in a new tab.

- [ ] **Step 6: Commit**

```bash
git add src/job_finder/web/templates/_job.html src/job_finder/web/templates/saved_job.html \
  src/job_finder/web/app.py src/job_finder/web/templates/saved.html \
  src/job_finder/web/static/app.css docs/architecture.md tests/test_added_web.py \
  tests/e2e/test_added.py
git commit -m "feat: a tap on an added job opens its detail"
```

### After the plan

- Deploy as usual (`docs/plan-deploy-asus.md`). No migration: the rollback is the
  written-down commit. Then the history entry, CLAUDE.md "Where we are" (step 3 done;
  next: a plan for step 4, the master CV one language at a time), and
  `/graphify . --update`.
- On the phone: Saved/Applied with Mark applied, List's message, an added job's detail.
- Android needs no change.
