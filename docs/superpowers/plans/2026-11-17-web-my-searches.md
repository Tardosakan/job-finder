# My searches on the web — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3b of the iPhone design (web half): each account lists, adds and removes
its own profession.hu keywords on a My searches page, linked from Me and the empty Feed.

**Architecture:** No migration: `saved_searches` already has `profile_id` and
`UNIQUE (profile_id, source, keyword)`, and `planned_searches()` already fetches a keyword
shared by two accounts once (`GROUP BY source, keyword`). New: three JSON endpoints, one
page with a small script, the caps checked in the web. The collector picks new searches up
at the next 07:00 run; the web never fetches (it never imports `pipeline`).

**Tech Stack:** FastAPI, pydantic, Jinja2, plain JS, pytest + BeautifulSoup, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3b. The
Android screen is Part 6.

## What the checks found (the spec asked the plan to confirm)

- **Caps:** at most **5** searches per account, **1 or 2** pages each (the web's limit; the
  CLI keeps its 1–5 for the author). The same keyword in two accounts: fetched once, at
  the larger page count (`planned_searches`).
- **Cost:** `ai_monthly_cap_usd` only stops the worker; enrich has no money cap. But a
  per-run cap exists: `max_details` (150, `JOB_FINDER_MAX_DETAILS`) bounds ad pages
  fetched and ads read by the AI per run, about $0.05 a day at today's ~$0.0003 an ad. No
  new cap is added.
- **Who sees what:** postings aren't tied to a search: every account sees every collected
  ad, through its own Filters (as today with the author's searches). A tester's keyword
  adds ads to everyone's pool; each person's job types and hide rules keep the feed theirs.

## Global Constraints

- Every request needs a known `Tailscale-User-Login`; an account sees and removes only its
  own searches (another account's id → 404). GETs are `query_only`; POSTs are JSON and
  pass the CSRF check.
- Every word in `strings/en.toml` and `hu.toml` (same keys); no words in templates/scripts.
- `web` never imports `pipeline`; CSS/JS through `static_url()`; no migration.
- `CLAUDE.md`'s profession.hu rule is updated: it now runs testers' keywords too (the
  author's choice, 2026-11-17), with the caps above, same `USER_AGENT` and spacing.
- The five checks before every commit.

## Review Focus

1. A keyword with odd spacing or capitals ("  Rendszer  Gazda ") is the same search as
   "rendszer gazda": stored normalised (`add_search` does it), shown normalised, a second
   add of it says "already have".
2. A sixth search is refused with the message, and the page keeps the five.
3. Removing a search another account also has: only this account's row goes; the keyword
   still runs for the other.
4. A keyword over 60 characters or blank (only spaces) is refused with its message.
5. Accented Hungarian keywords ("hálózatüzemeltető") round-trip unchanged.

---

### Task 1: The JSON endpoints

**Files:** `src/job_finder/db/searches.py`, `src/job_finder/web/api.py`,
`src/job_finder/web/app.py`, both catalogues; test `tests/test_searches_web.py` (new).

**Interfaces (produces):**
- `db/searches.py`: `MAX_ACCOUNT_SEARCHES = 5`, `MAX_ACCOUNT_PAGES = 2`,
  `MAX_KEYWORD_CHARS = 60`, `normalise_keyword(keyword: str) -> str` (what `add_search`
  already does inline; `add_search` uses it).
- `api.py`: `SearchOut(id: int, keyword: str, pages: int)`,
  `SearchesOut(searches: list[SearchOut], max_searches: int, max_pages: int)`,
  `SearchIn(keyword: str, pages: int = 2)`.
- Routes: `GET /api/searches` → `SearchesOut`; `POST /api/searches` (`SearchIn`) →
  `SearchesOut`; `POST /api/searches/{search_id}/remove` → `SearchesOut`.
  Only `source = "profession"` searches are listed and added.

Errors (422 unless said), with their strings:
`searches.error.blank` "Type a keyword first." (HU "Előbb írj be egy kulcsszót."),
`searches.error.too_long` "At most 60 characters." (HU "Legfeljebb 60 karakter."),
`searches.error.pages` "1 or 2 pages." (HU "1 vagy 2 oldal."),
`searches.error.too_many` "At most 5 searches: remove one first." (HU "Legfeljebb 5
keresés lehet: előbb törölj egyet."), 409 `searches.error.duplicate` "You already have this
search." (HU "Ez a keresés már megvan."), 404 `searches.error.unknown` "This search is
gone." (HU "Ez a keresés már nincs meg.").

- [ ] **Step 1: Failing tests** (`tests/test_searches_web.py`, two accounts as in
  `test_web.py`): `test_list_is_only_mine`; `test_add_normalises_and_lists`
  ("  Rendszer  Gazda " → keyword "rendszer gazda", pages 2); `test_add_keeps_accents`;
  `test_add_refuses` parametrised over blank, 61 chars, pages 0 and 3 → 422 with the
  English text; `test_sixth_is_refused` (5 then 422 too_many, still 5);
  `test_duplicate_is_409`; `test_remove_only_mine` (B removing A's id → 404, A's still
  there; A and B share a keyword, A removes it → B's row stays and `planned_searches`
  still has it); `test_post_needs_json` (a form POST is refused, as the other POSTs).
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build it. Length checked on the normalised keyword; the count under the
  same `writing()` transaction as the insert.
- [ ] **Step 4:** Tests pass; the five checks.
- [ ] **Step 5:** Commit `feat: My searches JSON API (list, add, remove)`.

### Task 2: The page, and its links from Me and the empty Feed

**Files:** create `templates/searches.html`, `static/searches.js`; modify `web/app.py`
(`GET /searches`), `templates/me.html` (an item after Filters), `templates/feed.html`
(the empty block: a "My searches" link beside Check filters), `static/app.css`, both
catalogues; tests `tests/test_searches_web.py`, `tests/e2e/test_searches.py` (new).

Strings: `searches.title` "My searches" (HU "Kereséseim"); `searches.sub` "Keywords looked
up on profession.hu each morning" (HU "Kulcsszavak, amelyeket minden reggel megnézünk a
profession.hu-n"); `searches.intro` "Each morning these are looked up on profession.hu.
Your filters then decide which jobs you see." (HU "Ezeket minden reggel megnézzük a
profession.hu-n. Hogy melyik állás jelenik meg, azt a szűrőid döntik el."); `searches.keyword`
"Keyword" (HU "Kulcsszó"); `searches.pages` "Pages" (HU "Oldalak"); `searches.add` "Add"
(HU "Hozzáadás"); `searches.remove` "Remove {keyword}" (HU "{keyword} törlése");
`searches.empty` "No searches yet. Add a job title or a skill, e.g. \"rendszergazda\"."
(HU "Még nincs keresésed. Adj meg egy munkakört vagy egy készséget, pl. \"rendszergazda\".");
`searches.next_run` "New searches bring their first jobs after the next morning run." (HU
"Az új keresések első állásai a következő reggeli futás után jönnek.").

- [ ] **Step 1: Failing tests.** `test_searches_page_lists_mine` (the page shows A's
  keywords, a `button[aria-label="Remove rendszergazda"]` each, the add form with
  `input[name=keyword][maxlength="60"]` and a 1 | 2 pages switch, 2 pressed);
  `test_searches_page_empty` (the empty line); `test_me_links_searches`
  (`a[href="/searches"]` on Me); `test_empty_feed_links_searches` (the empty Feed's block
  has `a[href="/searches"]`). e2e: add "tesztelő" → its row appears and the next-run line
  shows; remove it → gone; add a sixth → the error line shows the too_many text.
- [ ] **Step 2:** Run them; they fail.
- [ ] **Step 3:** Build it. The page renders the list server-side (works without JS for
  reading); `searches.js` posts add/remove and redraws from the returned `SearchesOut`
  (no reload), showing the API's `detail` on refusal and `jfText("offline")` without a
  network. The input is ≥ 16 px (no iOS zoom), `enterkeyhint="done"`, `autocapitalize="off"`.
  Back goes to Me.
- [ ] **Step 4:** Tests pass; the five checks; all e2e.
- [ ] **Step 5:** Commit `feat: My searches page, linked from Me and the empty Feed`.

### Task 3: The rule and the docs

**Files:** `CLAUDE.md` (the profession.hu rule), `docs/architecture.md` (the new page
and endpoints, where the web's pages are listed).

- [ ] **Step 1:** CLAUDE.md's rule: "profession's stays on by my choice … and runs every
  account's My searches keywords (at most 5 each, 1–2 pages; the author's choice,
  2026-11-17)". Keep it one line longer at most.
- [ ] **Step 2:** Commit `docs: My searches in the rules and the module map`.
