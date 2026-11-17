# Hungarian and English (Part 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every account picks Hungarian or English; the web pages, the scripts' texts and the
JSON API's server-built labels follow that choice on every request.

**Architecture:** A second catalogue, `web/strings/hu.toml`, with exactly `en.toml`'s keys. A
`ContextVar` in `web/strings.py` holds the request's language; the login middleware sets it
from the account (`profiles.language`, migration 0020), so `t()`/`tn()`/`t_html()`/
`js_strings()` need no new parameter and none of their ~hundreds of callers change. Texts
are stored as keys everywhere already (worker problems in `ai_requests.error`, check
reasons in `cv/checks.py`), so they follow too.

**Tech Stack:** Python 3, FastAPI/Starlette middleware, `contextvars`, TOML, Jinja2, plain JS.

**Spec:** `docs/superpowers/specs/2026-11-17-web-ios-parity-design.md` §Part 2.

## Global Constraints

- Languages: exactly `hu` and `en`. Type `Language = Literal["hu", "en"]` in
  `src/job_finder/language.py`, `LANGUAGES: tuple[Language, ...] = ("hu", "en")` (Hungarian first:
  the order the no-account pages use).
- `hu.toml` has exactly the same keys as `en.toml`, plurals included (a test enforces it).
- Existing accounts stay English (the migration's default). A new account made with the
  CLI is Hungarian unless `--language en` (the spec's proposal; **the author confirms**).
- Pages with no account behind them (`offline.html`, the "Not allowed" refusal) say their
  lines in both languages, Hungarian first. The manifest: `"name"` and `"short_name"` both
  `"Job Finder"` *(short_name was "Jobs": the author confirms, it renames the home-screen icon)*.
- Job ads are never translated: they are shown as written.
- `offline.html` changes → bump `CACHE` in `sw.js` (`offline-v2` → `offline-v3`).
- Schema goes 19 → 20: deploy in a maintenance window (`docs/plan-deploy-asus.md`, "An
  update with a new migration").
- The five checks (CLAUDE.md) before every commit.

## Review Focus

1. **Two accounts at once:** requests from a Hungarian and an English account interleave;
   each answer is in its own account's language (the context variable must not leak
   between requests). → Task 3, `test_two_accounts_each_get_their_language`.
2. **A translated text renames or drops a `{placeholder}`:** `.format()` raises KeyError on
   a renamed one, a dropped one silently loses the number. → Task 2,
   `test_hu_has_the_same_placeholders`.
3. **`time.weekdays` / `time.months` are split on spaces:** a Hungarian abbreviation with a
   space ("szept .") would shift every month. → Task 2, `test_hu_day_and_month_names_count`.
4. **The JSON API, not just pages:** the Android app and the web scripts read labels from
   `/api/*`; a Hungarian account gets Hungarian labels there too. → Task 3,
   `test_api_labels_follow_the_language`.
5. **Switching language on Me:** the page reloads in the new language; a failed save keeps
   the old choice and says so. → Task 3, `test_settings_language_round_trip` and
   `test_settings_rejects_other_languages`.

---

### Task 1: The language on the account (migration 0020)

**Files:**
- Create: `src/job_finder/db/migrations/0020_language.sql`, `src/job_finder/language.py`
- Modify: `src/job_finder/db/accounts.py` (`Account`, `add_account`, new `language`/`set_language`)
- Modify: `src/job_finder/cli.py` (`account add --language`, `account list` shows it)
- Test: `tests/test_accounts.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `Account.language: Language` (last field); `language(conn, profile_id) -> Language`
  (`"en"` for an unknown id, as `pay_period()` does); `set_language(conn, profile_id, language: Language) -> None`;
  `add_account(conn, name, *, login=None, language: Language = "en") -> Account`.
- `Language` and `LANGUAGES` live in a new tiny module `src/job_finder/language.py`
  (`db` must not import `web`); `web/strings.py` imports them from there.

- [ ] **Step 1: Write the failing tests** (`tests/test_accounts.py`)

```python
def test_existing_and_default_accounts_are_english(db):
    profile_id = ensure_default_profile(db)
    assert language(db, profile_id) == "en"

def test_add_account_with_a_language(db):
    anna = add_account(db, "anna", login="anna@x", language="hu")
    assert anna.language == "hu"
    assert language(db, anna.id) == "hu"
    assert account_for_login(db, "anna@x").language == "hu"

def test_set_language(db):
    anna = add_account(db, "anna")
    set_language(db, anna.id, "hu")
    assert language(db, anna.id) == "hu"

def test_the_column_refuses_other_languages(db):
    anna = add_account(db, "anna")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE profiles SET language = 'de' WHERE id = ?", (anna.id,))
```

And in `tests/test_cli.py`: `account add bob` makes `bob` Hungarian; `account add bob
--language en` English; `account list` prints the language in each row.

- [ ] **Step 2: Run them, expect FAIL** — `uv run pytest tests/test_accounts.py tests/test_cli.py -k language`

- [ ] **Step 3: Implement.** The migration, in the style of `0017_pay_period.sql`:

```sql
-- The language the app speaks to this account (Me → Language). Existing accounts were
-- English; the CLI makes new ones Hungarian unless told otherwise.
ALTER TABLE profiles ADD COLUMN language TEXT NOT NULL DEFAULT 'en'
    CHECK (language IN ('hu', 'en'));
```

Every `SELECT id, name, login` in `accounts.py` also reads `language`. `add_account`'s
default stays `"en"` so existing tests' accounts don't change; the CLI's `--language`
defaults to `"hu"` (choices `hu`, `en`).

- [ ] **Step 4: Run the tests, expect PASS**, then the five checks (the schema-number tests
  in `test_db.py`/`test_web.py` may need 19 → 20).

- [ ] **Step 5: Commit** — `feat: a language per account (schema 20)`

---

### Task 2: The Hungarian catalogue

**Files:**
- Create: `src/job_finder/web/strings/hu.toml`
- Test: `tests/test_strings.py`

**Interfaces:**
- Consumes: `catalogue(language)` (already takes the language; it reads `<language>.toml`).
- Produces: `hu.toml`, read by Task 3.

- [ ] **Step 1: Write the failing tests**

```python
def test_hu_has_exactly_the_keys_of_en():
    assert catalogue("hu").keys() == catalogue("en").keys()

@pytest.mark.parametrize("key", sorted(catalogue("en")))
def test_hu_has_the_same_placeholders(key):
    assert _placeholders(catalogue("hu")[key]) == _placeholders(catalogue("en")[key])

def test_hu_day_and_month_names_count():
    assert len(catalogue("hu")["time.weekdays"].split()) == 7
    assert len(catalogue("hu")["time.months"].split()) == 12
```

`_placeholders(text) -> set[str]` is a test helper: the field names `string.Formatter().parse(text)` yields (skip `None`).

- [ ] **Step 2: Run, expect FAIL** (no `hu.toml`).

- [ ] **Step 3: Write `hu.toml`.** Same tables, same order, same comments as `en.toml`,
  every value in plain everyday Hungarian (tegezés, as phone apps talk to their user; the
  author reviews the wording). Fixed choices:
  - `time.weekdays = "H K Sze Cs P Szo V"`, `time.months = "jan. febr. márc. ápr. máj. jún. júl. aug. szept. okt. nov. dec."`
  - Dates in Hungarian order: `time.date = "{month} {day}., {weekday} {time}"`,
    `time.date_year = "{year}. {month} {day}., {weekday} {time}"`, `time.day_month = "{month} {day}."`
  - Plurals keep `one` and `other` even where Hungarian says both the same ("1 állás", "3 állás").
  - `me.language_hu = "Magyar"`, `me.language_en = "English"` in **both** files (each
    language by its own name); Task 3 adds these keys to `en.toml` at the same time.
  - `number.thousands_suffix`: `"k"` in English, `"e"` in Hungarian (Task 4 uses it).

- [ ] **Step 4: Run `uv run pytest tests/test_strings.py`, expect PASS.**

- [ ] **Step 5: Commit** — `feat: the Hungarian catalogue`

---

### Task 3: Each request in its account's language

**Files:**
- Modify: `src/job_finder/web/strings.py` (the context variable; `t`, `tn`, `t_html`,
  `tn_html`, `js_strings` read it)
- Modify: `src/job_finder/web/app.py` (middleware sets it; `SettingsIn`/`SettingsOut`; Me's
  switch; template global `language`)
- Modify: `src/job_finder/web/templates/base.html` (`<html lang="{{ language() }}">`),
  `templates/me.html` (a Language card under Pay), `static/prefs.js` (its switch)
- Modify: `src/job_finder/web/strings/en.toml` + `hu.toml` (`me.language`, `me.language_label`, `me.language_hu`, `me.language_en`)
- Test: `tests/test_web.py`, `tests/test_api.py`, `tests/test_strings.py`

**Interfaces:**
- Consumes: Task 1's `language()`, `set_language()`, `Account.language`.
- Produces: in `web/strings.py`:
  - `current_language() -> Language` (the context variable's value, default `"en"`: the CLI
    and the worker never set it)
  - `use_language(language: Language) -> None` (sets it for the rest of this request)
  - `t_in(language: Language, key: str, **values) -> str` (one language, whatever the request's; Task 4)
- `SettingsIn.language: Language | None = None`, `SettingsOut.language: Language`.

- [ ] **Step 1: Write the failing tests**

```python
def test_t_follows_the_language():
    use_language("hu")
    assert t("offline.retry") == catalogue("hu")["offline.retry"]
    use_language("en")
    assert t("offline.retry") == "Retry"

def test_two_accounts_each_get_their_language(db_path):
    # anna (hu, login anna@x) and the default account (en); alternate requests.
    client = TestClient(create_app(web_settings(db_path)))
    for _ in range(3):
        assert 'lang="hu"' in client.get("/me", headers=ANNA_HU).text
        assert 'lang="en"' in client.get("/me", headers=ME).text

def test_api_labels_follow_the_language(...):
    # one job seen 3 days ago; GET /api/jobs/{id} as a Hungarian account
    assert job["age"] == tn_in("hu", "age.days", 3)   # or the field that holds the age label

def test_settings_language_round_trip(client):
    assert client.get("/api/settings", headers=ME).json()["language"] == "en"
    answer = client.post("/api/settings", headers=JSON, json={"language": "hu"})
    assert answer.json()["language"] == "hu"
    assert 'lang="hu"' in client.get("/", headers=ME).text

def test_settings_rejects_other_languages(client):
    assert client.post("/api/settings", headers=JSON, json={"language": "de"}).status_code == 422

def test_js_strings_follow_the_language():
    use_language("hu")
    assert js_strings()["not_saved"] == catalogue("hu")["js.not_saved"]
```

(Use the real field and key names you find; `tn_in` only if you need it in a test, as a
test helper.)

- [ ] **Step 2: Run, expect FAIL.**

- [ ] **Step 3: Implement.**
  - `strings.py`: `_language: ContextVar[Language] = ContextVar("language", default="en")`;
    every reader uses `catalogue(current_language())`.
  - The middleware: `account_id_for` becomes `account_for(login) -> Account | None`; after
    the account is found, `request.state.account_id = account.id` and
    `use_language(account.language)` **before** the CSRF checks (so their refusals are in
    the account's language) and before `call_next`. Starlette copies the context into the
    task that runs the endpoint and into the threadpool for sync endpoints, so the value set
    here reaches `t()` in the handler; the two-accounts test proves it.
  - Me: a "Language" card like Pay (`jf-switch`, two buttons labelled `me.language_hu` /
    `me.language_en`). In `prefs.js`, after a successful save of a new language,
    `location.reload()` (the server wrote the page's words); a failed save goes back to the
    server's choice and shows `jfText("not_saved")`, as Pay does. Part 3 moves both cards to
    a Settings page.

- [ ] **Step 4: Run the tests, expect PASS; then the five checks.** `test_every_catalogue_key_is_used` needs the new keys used in `me.html`.

- [ ] **Step 5: Commit** — `feat: every request speaks its account's language`

---

### Task 4: Numbers, and the pages with no account

**Files:**
- Modify: `src/job_finder/web/strings.py` (`in_both`, **your function**)
- Modify: `src/job_finder/web/app.py` (the 403 refusal; template globals `t_in`, `languages`)
- Modify: `src/job_finder/web/templates/offline.html` (both languages, `lang="hu"`)
- Modify: `src/job_finder/web/static/sw.js` (`CACHE = "offline-v3"`), `static/manifest.webmanifest`
- Modify: `src/job_finder/web/display.py` (`_thousands` suffix; dollars with the language's decimal mark)
- Modify: `src/job_finder/web/cv.py:205`, `src/job_finder/web/tailored.py:110` (`usd()`)
- Test: `tests/test_web.py`, `tests/test_display.py`, `tests/test_strings.py`

**Interfaces:**
- Consumes: Task 3's `t_in()`, `LANGUAGES`.
- Produces: `in_both(key: str) -> str`; `usd(amount: float) -> str` in `display.py`.

- [ ] **Step 1: Write the failing tests**

```python
def test_in_both_is_hungarian_first():
    assert in_both("error.not_allowed") == (
        catalogue("hu")["error.not_allowed"] + "\n" + catalogue("en")["error.not_allowed"]
    )

def test_auth_wrong_login_403(client):          # replaces the existing test's text check
    response = client.get("/", headers={"Tailscale-User-Login": "someone@else.com"})
    assert response.status_code == 403
    assert response.text == in_both("error.not_allowed")

def test_offline_page_in_both_languages(client):
    page = text_of(client.get("/offline", headers=ME))
    assert page.index(catalogue("hu")["offline.title"]) < page.index("Can't reach the Asus")

def test_thousands_suffix_follows_the_language():
    use_language("hu"); assert _thousands(540_000) == "540e"
    use_language("en"); assert _thousands(540_000) == "540k"

def test_usd_decimal_mark():
    use_language("hu"); assert usd(5) == "$5,00"
    use_language("en"); assert usd(5) == "$5.00"
```

- [ ] **Step 2: Run, expect FAIL.**

- [ ] **Step 3: Implement.**
  - **`in_both(key: str) -> str` is yours** (the signature, docstring and test are ready
    in `strings.py`): the key's text in each of `LANGUAGES`, in that order, one per line.
    It needs no placeholders: the pages that use it say fixed sentences.
  - The middleware's no-account 403 returns `PlainTextResponse(in_both("error.not_allowed"), 403)`.
  - `offline.html`: each text twice, `t_in("hu", …)` then `t_in("en", …)`, Hungarian
    first; one Retry button labelled `Újra / Retry` from the two catalogues. `lang="hu"`.
  - `usd(amount)`: `f"${amount:.2f}"` with `.` → `t("number.decimal")` (add `number.decimal`
    `"."` / `","`); `cv.py` and `tailored.py` call it. Thousands keep the no-break space in
    both languages (already the Hungarian way, and fine in English).
  - Manifest `short_name` → `"Job Finder"`.

- [ ] **Step 4: Run the tests, expect PASS; then the five checks.**

- [ ] **Step 5: Commit** — `feat: the no-account pages in both languages; numbers per language`

---

### Task 5: Deploy and check on the phone

- [ ] **Step 1:** Merge to `main`, push. On the Asus, in a maintenance window (outside
  06:25–07:40): stop the timers and `job-finder-web`, backup with the **old** code, `git pull`,
  `uv sync --frozen`, `uv run job-finder init` (schema 20), start everything
  (`docs/plan-deploy-asus.md`).
- [ ] **Step 2 (the author, second phone as `tester`):** Me → Language → Magyar: the page
  reloads in Hungarian; the Feed, a detail, Saved, the CV pages too. Your own phone stays
  English, and the Android app still works (its labels from the API stay English for you).
- [ ] **Step 3:** `docs/history.md` entry (deploy, rollback target, backup name); CLAUDE.md
  "Where we are"; `/graphify . --update`.
