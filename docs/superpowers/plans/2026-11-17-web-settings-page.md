# The web's Settings page and no automatic CV for new accounts — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Part 3, step 1 of the iPhone design. Pay, Language and "Make a CV after a like"
move from Me to their own Settings page (linked from Me, like Android's), and
`job-finder account add` makes new accounts with the CV switch off.

**Architecture:** One new GET route `/settings` renders a new `settings.html` that uses the
same markup, `data-*` hooks and `prefs.js` handlers as Me's cards today, so no JS logic
changes. Me keeps the CV list items, the photo and Appearance (Android keeps Appearance on
Me), and gains a Settings item. `add_account()` gets a `cv_after_like` keyword. The CLI
passes `False`, the same way it passes `hu` for the language. No schema change: the
column's default stays 1.

**Tech Stack:** FastAPI, Jinja2, plain JS (`prefs.js`), SQLite, pytest + BeautifulSoup.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md`, Part 3 item 1.
Steps 2–5 of Part 3 (filters form, Saved/Applied, master CV, the rest) get their own plans.

## Global Constraints

- Every word comes from both catalogues (`web/strings/en.toml`, `hu.toml`, same keys:
  `test_hu_has_exactly_the_keys_of_en`). Templates have no words of their own.
- Every request needs a known `Tailscale-User-Login`; GETs open the DB `query_only` and
  never write (`test_get_routes_do_not_write`).
- CSS/JS links go through `static_url()`.
- "No automatic CV for new accounts: `account add` sets `cv_after_like` off (the column's
  default stays 1, so existing accounts keep theirs), as it sets `hu`."
- No new migration.

## Review Focus

1. **A stranger opens `/settings`:** they get 403, the same as `/me`. Test in Task 2.
2. **Back from Settings goes to Me**, not the Feed (as Android). Test in Task 2.
3. **A Hungarian account on `/settings`** sees only Hungarian words (title, Me's Settings
   item). The catalogue key tests cover this once the keys exist in both files. Task 2 adds
   a `hu` assertion.
4. **Me without the moved cards still runs `prefs.js`** (the theme switch). The handlers
   loop over what they find, so no JS change is needed, but `test_static_links_are_versioned`
   must list both `/me` and `/settings` for `prefs.js`. Task 2.
5. **An existing account keeps its CV switch** after the deploy, because only `account add`
   changes. Task 1 tests that `add_account()` without the keyword still gives 1.

---

### Task 1: `account add` makes accounts with the CV switch off

**Files:**
- Modify: `src/job_finder/db/accounts.py` (`add_account`, around lines 54–73)
- Modify: `src/job_finder/cli.py` (`_account_add`, around line 359; the `--language` help nearby)
- Test: `tests/test_accounts.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `add_account(conn, name, *, login=None, language="en", cv_after_like=True) -> Account`.
  It writes the column in the INSERT. `Account` stays the same (no new field).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_accounts.py
def test_add_account_can_start_without_the_cv_switch(db):
    anna = add_account(db, "anna", cv_after_like=False)
    assert cv_after_like(db, anna.id) is False
    assert cv_after_like(db, add_account(db, "bob").id) is True  # the default stays on

# tests/test_cli.py
def test_account_add_turns_cv_after_like_off(tmp_path):
    s = settings(tmp_path)
    assert cli.main(["account", "add", "bob"], settings=s) == 0
    conn = open_db(s.db_path)
    rows = dict(conn.execute("SELECT name, cv_after_like FROM profiles"))
    conn.close()
    assert rows == {"default": 1, "bob": 0}
```

- [ ] **Step 2: Run them, expect failures**

Run: `uv run pytest tests/test_accounts.py::test_add_account_can_start_without_the_cv_switch tests/test_cli.py::test_account_add_turns_cv_after_like_off -v`
Expected: the first fails with `TypeError: unexpected keyword argument 'cv_after_like'`, the second with `bob: 1`.

- [ ] **Step 3: Implement**

Add the keyword to `add_account()` and to its INSERT. In `_account_add`, pass
`cv_after_like=False`. Add one line to the `account add` help/epilog: new accounts start
with "CV after a like" off, and they can switch it on in Settings.

- [ ] **Step 4: Run the five checks** (CLAUDE.md). All clean.

- [ ] **Step 5: Commit**

```bash
git add src/job_finder/db/accounts.py src/job_finder/cli.py tests/test_accounts.py tests/test_cli.py
git commit -m "feat: account add starts new accounts with CV after a like off"
```

### Task 2: the Settings page, linked from Me

**Files:**
- Create: `src/job_finder/web/templates/settings.html`
- Modify: `src/job_finder/web/templates/me.html` (remove the CV switch, Pay and Language; add the Settings item)
- Modify: `src/job_finder/web/app.py` (new `GET /settings`; trim `/me`'s context)
- Modify: `src/job_finder/web/strings/en.toml`, `hu.toml` (`[me]` section)
- Modify: `src/job_finder/web/static/prefs.js` (comments only: "Me →" becomes "Settings →")
- Modify: `docs/architecture.md` (the web pages list)
- Test: `tests/test_web.py`, `tests/test_languages.py`

**Interfaces:**
- Consumes: the existing `POST /api/settings` and `prefs.js` hooks `data-cv-after-like`,
  `data-pay-choice`, `data-pay-message`, `data-language-choice`, `data-language-message`.
  All of them stay unchanged.
- Produces: `GET /settings` (HTML). The strings `me.settings` = "Settings" / "Beállítások"
  and `me.settings_sub` = "Pay, language, CV after a like" / "Fizetés, nyelv, önéletrajz kedvelés után".

**The page, top to bottom** (each section a `me-card`, as on Me today, same markup moved):
the Back arrow to `/me` (override `{% block back %}`, `aria-label` `nav.back`), the title
`me.settings`; **Pay** (unchanged card); **Language** (unchanged card); **CV** with the
`data-cv-after-like` switch and its `cv_after_like_sub` line (heading `cv.title`).
Head block: `prefs.js` via `static_url()`. Status block empty, as on Me.

**Me after the change:** the problem banner, the CV and Filters items, a third item
`<a class="jf-item" href="/settings">` with icon `settings`, title `me.settings`, sub
`me.settings_sub`, then the photo card (heading `cv.title`, photo only), then Appearance.
`/me` stops passing `cv_after_like`, `pay_period`, `pay_choices` and `language_choices`.
`/settings` passes them.

- [ ] **Step 1: Move and write the failing tests**

Move `test_me_shows_the_pay_switch_with_the_saved_choice` (test_web.py) and
`test_me_has_the_language_switch` (test_languages.py) to `GET /settings` and rename them
`test_settings_…`. Then add:

```python
def test_settings_has_the_cv_switch_with_the_saved_choice(client):
    client.post("/api/settings", json={"cv_after_like": False}, headers=JSON)
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    switch = soup.select_one("[data-cv-after-like]")
    assert switch is not None and switch["aria-pressed"] == "false"

def test_me_links_settings_and_keeps_only_the_theme(client):
    soup = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    assert soup.select_one('main a.jf-item[href="/settings"]') is not None
    for hook in ("data-cv-after-like", "data-pay-choice", "data-language-choice"):
        assert soup.select_one(f"[{hook}]") is None
    assert soup.select("[data-theme-choice]")

def test_settings_back_goes_to_me(client):
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    back = soup.select_one("header.jf-topbar a.jf-btn--icon")
    assert back is not None and back["href"] == "/me"

def test_settings_needs_the_login(client):
    assert client.get("/settings").status_code == 403
    assert client.get("/settings", headers={LOGIN_HEADER: "someone@else"}).status_code == 403

# tests/test_languages.py
def test_settings_speaks_hungarian(client):
    page = client.get("/settings", headers=ANNA).text
    assert catalogue("hu")["me.settings"] in page
```

Add `"/settings"` to `test_get_routes_do_not_write`'s paths, and `("/settings", "prefs.js")`
to `test_static_links_are_versioned`.

- [ ] **Step 2: Run them, expect failures**

Run: `uv run pytest tests/test_web.py tests/test_languages.py -k "settings or me_links" -v`
Expected: FAIL, `/settings` gives 404.

- [ ] **Step 3: Implement** the route, `settings.html`, the Me changes and the strings, as
described above. The `/settings` handler copies `/me`'s pattern (`reading()`, `page()`).

- [ ] **Step 4: Run the five checks.** All clean, including `test_strings.py` (no unused
keys, no template words).

- [ ] **Step 5: Look at it.** Run `uv run job-finder web` locally. Open `/me` → Settings →
switch Pay, Language and CV, reload, and check each choice stays. Back returns to Me.
Do it in English and in Hungarian.

- [ ] **Step 6: Docs and commit.** In `docs/architecture.md`'s web section, name
`settings.html` and say Me links to it.

```bash
git add src/job_finder/web docs/architecture.md tests/test_web.py tests/test_languages.py
git commit -m "feat: the web's Settings page (pay, language, CV after a like), linked from Me"
```

### After the plan

- Deploy as usual (`docs/plan-deploy-asus.md`). No migration. Then the history entry and
  CLAUDE.md "Where we are": step 1 done, the manual "switch it off on the tester phone"
  line goes away. The `tester` account still needs its switch off once, by hand
  (Settings → CV after a like), because existing accounts keep theirs.
- Android needs no change (its Settings has no CV switch; the spec doesn't ask for one).
