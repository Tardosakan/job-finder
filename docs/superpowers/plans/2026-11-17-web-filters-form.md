# The web's Filters as a form — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3, step 2 of the iPhone design. The web's read-only Filters page becomes
the form the Android app has: the CV banner with "Looks right", the hidden count, then
Where, Job types, My level, Languages I speak, Hide titles with. Each change saves at once.

**Architecture:** No server API change: `POST /api/filters/form` and `/api/filters/confirm`
already do the work (`docs/plan-filters-form.md`, Task 5). `GET /filters` renders the form
from `get_form()` and puts the form as JSON in the page. A new `filters.js` builds the
whole new form for each change, POSTs it, and on success reloads the page, so the server
renders the truth (chips, the years line, the hidden count). On a refusal it shows the
server's text under that section and changes nothing. Reload, not client-side templating:
the web stays plain JS with full page loads (the design's approach A), and the browser
keeps the scroll position on `location.reload()`.

**Tech Stack:** FastAPI, Jinja2, plain JS, pytest + BeautifulSoup, Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3 item 2.
Android reference: `job-finder-android` `ui/filters/FiltersScreen.kt` and
`FiltersViewModel.kt` (behaviour, not pixels).

## Global Constraints

- Every word comes from both catalogues (`web/strings/en.toml`, `hu.toml`, same keys);
  templates and scripts have no words of their own (`tests/test_strings.py`).
- "Half-translated screens: a Hungarian user meets English words in the app's own UI"
  is a failure, so language chips show the language's name in the page's language.
- Every request needs a known `Tailscale-User-Login`; GETs open the DB `query_only`;
  POSTs are JSON (the API already enforces this).
- CSS/JS links go through `static_url()`. No new migration, no new endpoint.
- Inputs at ≥ 16 px (iOS zooms on focus below that; spec Part 4).
- The five checks before every commit (`CLAUDE.md`).

## Claude's calls

- **`/api/filters/families` is not used by the web.** Job types are part of the form;
  the families POST stays only for the installed old app. The spec names it as one of the
  endpoints that exist, not one the page must call.
- **The rule list goes** (as on Android). `filters_now()` and the API's `job_types`,
  `rules`, `off` lines stay: Android and the API tests still read them. Only
  `hidden_now` is shown.
- **An account with hand-imported rules and no form** sees an empty form; its first save
  gets the server's 409 "convert first" text under that section (as on Android). In
  practice only the author's account had such rules, and it is converted.
- **Save then reload.** One save at a time: while one runs, every control in the form is
  disabled and further taps are ignored.

## Review Focus

1. **A Hungarian account** sees Hungarian everywhere on `/filters`: section headings, the
   level chips, the language chips ("angol", not "English"). Test in Task 1.
2. **A place the server doesn't know** ("Debrecenn") → the server's 422 text under Where,
   the chips as before, the typed word still in the field. Test in Task 2.
3. **A second tap while a save runs** sends no second POST. Test in Task 2.
4. **A new tester's account** (state `empty`, no rules): five empty sections, no banner, no
   "Looks right"; the first save works. Test in Task 1 (page) and Task 2 (save).
5. **iPhone zoom on focus:** the add fields and the years field have a computed font size
   of at least 16 px. Test in Task 2.

---

### Task 1: the page renders the form

**Files:**
- Modify: `src/job_finder/rank/form.py` (add `language_label`)
- Modify: `src/job_finder/web/app.py` (`GET /filters`, around line 565)
- Rewrite: `src/job_finder/web/templates/filters.html`
- Modify: `src/job_finder/web/strings/en.toml`, `hu.toml` (`[filters]`, `[js]`, `me.filters_sub`)
- Modify: `src/job_finder/web/static/app.css` (the form's few rules; drop `.filter-rule*`, `.is-off`)
- Test: `tests/test_form.py`, `tests/test_web.py`, `tests/test_languages.py`

**Interfaces:**
- Consumes: `get_form(conn, profile_id) -> tuple[FilterForm | None, FilterState]`,
  `form_out(form) -> FormOut` (`web/api.py`), `filters_now(...)` (its `hidden_now`).
- Produces:
  - `language_label(language: str, ui: str) -> str` in `rank/form.py`: **your function**
    (the author writes the body). Docstring: "How a stored language (English lowercase,
    "english") is shown in the app's language `ui` ("en" or "hu"): "English" in English,
    "angol" in Hungarian. A language not in `_LANGUAGES` is shown as stored."
  - `GET /filters` context: `form: FormOut`, `state: FilterState`, `hidden_now: int`,
    `language_labels: dict[str, str]` (stored language → label).
  - Page hooks for Task 2: `<div data-filters>` around the form;
    `<script type="application/json" id="jf-filters-form">` = `form.model_dump() | tojson`;
    per section `<section class="filter-block" data-section="where|job_types|level|languages|hide_titles">`
    with `<p role="status" data-filters-message>`; the banner's message the same with
    `data-section="check"`; chips `<button type="button" data-remove="<list>" data-word="<stored word>">`
    where `<list>` is `places|job_types|languages|hide_titles`; add fields
    `<form class="filter-add" data-add="<list>"><input type="text" name="word" maxlength="60"><button>`;
    `<button data-remote-ok aria-pressed>`; level chips `<button data-level="entry|…" aria-pressed>`
    in a `.jf-switch`; years `<form data-max-years><input type="text" inputmode="numeric" name="years" maxlength="2">`
    (only for entry and junior); `<button data-looks-right>` (only in `filled`).

**The page, top to bottom:** when `state == "filled"`, the banner `filters.filled` with
"Looks right"; the hidden-count banner (as today, `filters.hidden_now` + `filters.several`);
the five sections in Android's order, each heading from the catalogue, each list's chips
then its add field; Where also has the Remote switch; My level has the four level chips and,
for entry/junior, the years line (`filters.max_years`, the field, Set, `filters.max_years_hint`);
the closing note `filters.next_run`. Counties come as "<name> megye" from `form_out()`
(unchanged).

**Strings** (en / hu), new under `[filters]`:

| key | en | hu |
|---|---|---|
| `filled` | Filled in from your CV. Check each part and change what's wrong. | Az önéletrajzodból töltöttük ki. Nézd át minden részét, és javítsd, ami nem stimmel. |
| `looks_right` | Looks right | Rendben van |
| `where` | Where | Hol |
| `new_place` | Town or county | Település vagy megye |
| `remote_ok` | Remote is OK | Távmunka is jó |
| `new_job_type` | New job type | Új munkakör |
| `level` | My level | A szintem |
| `level_entry` / `_junior` / `_medior` / `_senior` | Entry / Junior / Medior / Senior | Pályakezdő / Junior / Medior / Senior |
| `max_years` | Hide jobs that ask for N+ years of experience | Rejtsd el, ahol legalább N év tapasztalatot kérnek |
| `max_years_field` | N | N |
| `max_years_hint` | N, 1 to 30. Empty: no limit. | N: 1 és 30 között. Üresen: nincs korlát. |
| `set` | Set | Beállít |
| `languages` | Languages I speak | Nyelvek, amiket beszélek |
| `new_language` | Language | Nyelv |
| `hide_titles` | Hide titles with | Rejtsd el, ha a címben szerepel |
| `new_title_word` | Word in the title | Szó a címben |
| `add` | Add | Hozzáad |
| `remove` | Remove {word} | {word} törlése |
| `next_run` | A job that a looser filter lets back in may only show after the next morning run. | Egy lazább szűrő által visszaengedett állás lehet, hogy csak a következő reggeli futás után jelenik meg. |

`[js]`: `filters_save_failed` = "Couldn't save. This part is as before." /
"Nem sikerült menteni. Ez a rész a régi maradt." `me.filters_sub` becomes "Where, job
types, level, languages, title words" / "Hol, munkakörök, szint, nyelvek, címszavak".
Remove the keys the page no longer uses (`test_every_catalogue_key_is_used` names them;
expect `rules`, `off`, `empty`, `how_to_change`, `set_in_app`; keep any that `display.py`
still uses for the API lines).

- [ ] **Step 1: Write the failing tests**

`tests/test_form.py`:
```python
def test_language_label_follows_the_app_language():
    assert language_label("english", "en") == "English"
    assert language_label("english", "hu") == "angol"
    assert language_label("klingon", "hu") == "klingon"
```

`tests/test_web.py`: replace the six read-only tests (`test_filters_lists_every_rule_with_its_count`
… `test_filters_without_rules_says_how_to_add_them`; keep `test_filters_reached_from_feed_and_me`)
with:
```python
def test_filters_shows_the_saved_form(tmp_path):
    # filters_db + save_form(FilterForm(settlements=("Debrecen",), counties=("Pest",),
    #   remote_ok=True, job_types=("help desk",), level="junior", max_years=3,
    #   languages=("english",), hide_titles=("senior",)), "confirmed")
    soup = ...  # GET /filters
    chips = lambda lst: [b["data-word"] for b in soup.select(f'[data-remove="{lst}"]')]
    assert chips("places") == ["Debrecen", "Pest megye"]
    assert chips("job_types") == ["help desk"]
    assert chips("languages") == ["english"]
    assert chips("hide_titles") == ["senior"]
    assert soup.select_one("[data-remote-ok]")["aria-pressed"] == "true"
    assert [b["data-level"] for b in soup.select('[data-level][aria-pressed="true"]')] == ["junior"]
    assert soup.select_one("[data-max-years] input")["value"] == "3"
    assert soup.select_one("[data-looks-right]") is None  # confirmed: no banner
    assert json.loads(soup.select_one("#jf-filters-form").string)["max_years"] == 3

def test_filters_sections_are_in_androids_order(client):
    soup = ...  # GET /filters
    assert [s["data-section"] for s in soup.select("section[data-section]")] == [
        "where", "job_types", "level", "languages", "hide_titles"]

def test_filters_years_only_for_entry_and_junior(tmp_path):
    # medior form → no [data-max-years]; entry → one

def test_filters_filled_shows_the_banner_and_looks_right(tmp_path):
    # save_form(..., "filled") → [data-looks-right] present, text has catalogue("en")["filters.filled"]

def test_filters_of_an_empty_account_shows_empty_sections(tmp_path):  # Review Focus 4
    # my_account only, no rules, no form → five sections, no [data-remove], no banner,
    # no level pressed, "0 jobs hidden right now"

def test_filters_hidden_count_leaves_out_running_run_and_decided_jobs(tmp_path):
    # the old test's setup; assert "1 job hidden right now", then after swipe(..., "pass")
    # "0 jobs hidden right now"
```
Add `("/filters", "filters.js")` to `test_static_links_are_versioned`.

`tests/test_languages.py`:
```python
def test_filters_speaks_hungarian(client):  # Review Focus 1
    # Anna's account (hu) with a form: languages=("english",), level="entry"
    soup = ...  # GET /filters, headers=ANNA
    hu = catalogue("hu")
    text = soup.get_text(" ", strip=True)
    for key in ("filters.where", "filters.level", "filters.level_entry", "filters.hide_titles"):
        assert hu[key] in text
    assert "angol" in text and "English" not in text
```

- [ ] **Step 2: Run them, expect failures**

Run: `uv run pytest tests/test_form.py tests/test_web.py tests/test_languages.py -k "filters or language_label" -v`
Expected: FAIL (`language_label` missing, no `data-section`).

- [ ] **Step 3: The author writes `language_label()`'s body.** Run
`uv run pytest tests/test_form.py -k language_label`.

- [ ] **Step 4: Implement** the route context, the template, the strings and the CSS as
described. `filters.js` is linked from the head block (Task 2 writes it; create it now
holding only its header comment so the link and `node --check` work). Chips reuse
`.jf-chip` with a close icon; the add fields copy `.cv-field input`'s look at
`font: 400 16px/22px`.

- [ ] **Step 5: Run the five checks.** All clean.

- [ ] **Step 6: Commit**

```bash
git add src/job_finder/rank/form.py src/job_finder/web tests/test_form.py tests/test_web.py tests/test_languages.py
git commit -m "feat: the web's Filters page shows the form"
```

### Task 2: `filters.js` saves each change

**Files:**
- Modify: `src/job_finder/web/static/filters.js`
- Create: `tests/e2e/test_filters.py`
- Modify: `docs/architecture.md` (the web pages list: Filters is a form, `filters.js`)

**Interfaces:**
- Consumes: Task 1's hooks; `POST /api/filters/form` (body: `places`, `remote_ok`,
  `job_types`, `level`, `max_years`, `languages`, `hide_titles`) and
  `POST /api/filters/confirm` (no body), both answering `FiltersOut` or a 4xx with
  `{"detail": "<text>"}`; `jfText("filters_save_failed")`.

**Behaviour** (Android's `FiltersViewModel`):
- Add (submit of `[data-add]`): spaces tidied (trim, runs of spaces → one); blank, or
  already in the list in any case → nothing. Otherwise save the form with the word at the end.
- Remove (`[data-remove]`): the list without that word (the last one may go too).
- Remote: the opposite of `aria-pressed`.
- Level: the picked one again → no level; medior/senior also set `max_years` to null.
- Years (submit of `[data-max-years]`): empty → null, else the number; same as now → nothing.
  The server checks the range.
- Looks right: `POST /api/filters/confirm`.
- A save: if one is running, ignore. Else disable every button and input inside
  `[data-filters]`, clear the messages, POST. 2xx → `location.reload()`. A 4xx whose
  `detail` is a string → that text in the section's `[data-filters-message]`; anything
  else (network, 5xx) → `jfText("filters_save_failed")` there. After a failure, enable
  the controls again; the typed text stays in its field.

- [ ] **Step 1: Write the failing e2e tests** (`tests/e2e/test_filters.py`, `-m e2e`).
Each test first gives the account a form by opening `tmp_path / "jobs.db"` and calling
`save_form(conn, 1, FilterForm(...), "confirmed")` (the `server` fixture and the test share
`tmp_path`), so a save is not refused as "convert first".

```python
def test_add_a_place_and_it_stays(phone: Page) -> None:
    # fill [data-add="places"] input with "  szeged ", press Enter
    # after the reload: a [data-remove="places"][data-word="Szeged"] chip

def test_an_unknown_place_says_why_and_keeps_the_word(phone: Page) -> None:  # Review Focus 2
    # "Debrecenn" + Enter → section "where" message contains "Debrecenn";
    # the chips are as before; the input's value is still "Debrecenn"

def test_remove_a_title_word(phone: Page) -> None:
    # tap [data-remove="hide_titles"][data-word="senior"] → after reload, gone

def test_medior_hides_the_years(phone: Page) -> None:
    # form level="entry", max_years=3 → tap [data-level="medior"] → no [data-max-years]

def test_looks_right_takes_the_banner_away(phone: Page) -> None:
    # form saved "filled" → tap [data-looks-right] → after reload, no banner

def test_a_second_tap_while_saving_sends_nothing(phone: Page) -> None:  # Review Focus 3
    # page.route("**/api/filters/form", hold the first request until released, count calls);
    # tap the Remote switch twice → exactly one POST

def test_fields_do_not_zoom_on_the_iphone(phone: Page) -> None:  # Review Focus 5
    # every input in [data-filters]: float(computed font-size) >= 16
```

- [ ] **Step 2: Run them, expect failures**

Run: `uv run pytest tests/e2e/test_filters.py -m e2e -v`
Expected: the save tests FAIL (nothing happens on submit), the font-size test passes
already from Task 1.

- [ ] **Step 3: Implement `filters.js`** as described. One `save(section, url, body)`
helper does the busy flag, the POST and the messages; the handlers only build the body.

- [ ] **Step 4: Run** the e2e tests above, then the five checks. All clean.

- [ ] **Step 5: Look at it.** `uv run job-finder web` locally: add and remove a chip in each
list, toggle Remote, pick and unpick a level, set the years, try "Debrecenn". The page
keeps its scroll position after each save. Then the same in Hungarian (Settings → Magyar).

- [ ] **Step 6: Commit**

```bash
git add src/job_finder/web/static/filters.js tests/e2e/test_filters.py docs/architecture.md
git commit -m "feat: the web's Filters form saves each change"
```

### After the plan

- Deploy as usual (`docs/plan-deploy-asus.md`). No migration: the rollback is the
  written-down commit. Then the history entry, CLAUDE.md "Where we are" (step 2 done;
  next: a plan for step 3, Saved and Applied), and `/graphify . --update`.
- On the phone (Chrome, and the tester's iPhone when one is at hand): change a title word,
  then check the Feed.
- Android needs no change.
