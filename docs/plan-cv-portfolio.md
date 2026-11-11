# CV "Portfólió és linkek" section — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the master CV gets a list of portfolio items (name, link, optional short line)
and projects get an optional link; the tailoring AI picks the items that fit each ad (or
none) by index, code copies them, and the CV shows a "PORTFÓLIÓ ÉS LINKEK" row with
clickable links.

**Architecture:** a new `portfolio: list[PortfolioItem]` in `MasterCV` (the CV body, not
`Contact`: the AI never sees contact details and must see these to pick them) and
`Project.url`. Picks follow the `qualifications` pattern (`TailorAnswer` index list →
`build_tailored` copies). The web Master CV page and the app's `/api/cv/view` are built
from `MasterCV.model_fields`, so the section reaches both with labels and an item line
only. Old rows load with the new fields empty; no DB migration (the CV is JSON in one
column).

**Tech Stack:** Python 3.12, Pydantic, FastAPI, Typst (`typst` package), Anthropic SDK.

**Spec:** `docs/superpowers/specs/2026-11-11-cv-rules-and-links-design.md` (approved
2026-11-11). Branch `cv-polish` (after `bd6b931`).

## Global Constraints

- The AI never writes, shortens or changes a URL; code copies it. The AI may pick none.
- Field-neutral: nothing assumes GitHub or IT (CLAUDE.md Rules). Tests use a gallery and
  a website as well as code links.
- A URL is copied, never translated (`_KEPT`); the item's `name` and `description` are
  wording and translated (a name such as "Fotógaléria" is a word).
- Only `http://` / `https://` links, or a bare address (`github.com/x`), which gets
  `https://`. Anything else (`javascript:`, `file:`, spaces) is refused when saved.
- Headings: "Portfólió és linkek" / "Portfolio & links"; default place: right after
  projects.
- `Contact.links` stays as it is and stays in the header.
- `web` never imports `cv.ai`, `worker` (unchanged rule); every prompt or schema change
  bumps its version: `cv-import-v3`, `cv-translate-v3`, `cv-mirror-v2`; the tailor
  prompt stays `cv-tailor-v8` (not deployed yet).
- The AI schemas stay strict and without nulls (`_without_nulls`, the "grammar too
  large" limit): `test_import_schema_is_strict`, `test_ai_schemas_have_no_nulls`.

## Review Focus

1. A link typed without a scheme (`github.com/szabo`, `www.example.hu/galeria`) is
   clickable (`https://` added) and shown without `https://`, `www.` or a trailing `/`.
2. A stored master CV row from before this change (no `portfolio`, projects without
   `url`) loads, edits and tailors as before; a saved tailored CV loads too.
3. A long link (120 characters) does not run off the page: the CV still renders, one
   page for the sample.
4. A translation or mirror that changes a URL is a problem (`translation_problems`),
   like a changed date.
5. A portfolio item whose URL is also in `Contact.links` is reported by the existing
   contact check (`cv.problem.contact`), not silently printed twice.

---

### Task 1: The data (model, loading, import, translation)

**Files:**
- Modify: `src/job_finder/cv/model.py` (`PortfolioItem`, `MasterCV.portfolio`,
  `Project.url`, `load_master()`)
- Modify: `src/job_finder/db/cv.py:417` (use `load_master`)
- Modify: `src/job_finder/cv/checks.py` (`_KEPT`)
- Modify: `src/job_finder/cv/ai.py` (`IMPORT_PROMPT`, `TRANSLATE_PROMPT`,
  `MIRROR_PROMPT`, versions)
- Test: `tests/test_cv_model.py`, `tests/test_cv_checks.py`, `tests/test_cv_ai.py`,
  `tests/test_cv_store.py`, `tests/factories.py` (`sample_cv()` gets one portfolio item
  and a project url)

**Interfaces:**
- Produces: `class PortfolioItem(_Record): name: str; url: WebUrl; description: str | None`;
  `MasterCV.portfolio: list[PortfolioItem]` (last field); `Project.url: WebUrl | None`;
  `WebUrl` (an `Annotated[str, AfterValidator(_web_url)]`);
  `load_master(raw: str) -> MasterCV`.

- [ ] **Step 1: Write the failing tests**

```python
def test_old_master_row_loads_with_empty_portfolio():
    raw = sample_cv().model_dump()
    del raw["portfolio"]
    for p in raw["projects"]:
        del p["url"]
    cv = load_master(json.dumps(raw))
    assert cv.portfolio == [] and all(p.url is None for p in cv.projects)

@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "a b.hu", ""])
def test_portfolio_url_refuses_non_web(url):
    with pytest.raises(ValidationError):
        PortfolioItem(name="Galéria", url=url, description=None)

@pytest.mark.parametrize("url", ["https://example.hu/galeria", "github.com/szabo", "www.example.com"])
def test_portfolio_url_takes_web_addresses(url):
    assert PortfolioItem(name="X", url=url, description=None).url == url

def test_translation_must_keep_urls():  # tests/test_cv_checks.py
    out = sample_cv().model_copy(deep=True)
    out.portfolio[0].url = "https://other.example"
    assert translation_problems(sample_cv(), out) == [
        f"portfolio[0].url: 'https://other.example', was {sample_cv().portfolio[0].url!r}"
    ]

def test_import_prompt_splits_profile_links_from_portfolio():  # tests/test_cv_ai.py
    assert "portfolio" in IMPORT_PROMPT and CV_IMPORT_VERSION == "cv-import-v3"
    assert "Keep every URL exactly" in TRANSLATE_PROMPT and "Keep every URL exactly" in MIRROR_PROMPT
```

The existing `test_import_schema_is_strict` and `test_ai_schemas_have_no_nulls` must
still pass with the new fields (they read `IMPORT_SCHEMA`).

- [ ] **Step 2: Run** `uv run pytest tests/test_cv_model.py tests/test_cv_checks.py tests/test_cv_ai.py -q`.
Expected: the new tests FAIL (`load_master`, `PortfolioItem` not defined).

- [ ] **Step 3: Implement.**
  - `_web_url(value)`: no whitespace, not empty; a scheme, if any, is `http` or `https`
    (`urllib.parse.urlsplit`); the stored value stays as typed.
  - `load_master(raw)`: like `load_contact()`: `data.setdefault("portfolio", [])`, and
    `setdefault("url", None)` on each project, then `MasterCV.model_validate`. Use it in
    `db/cv.py::_stored`.
  - `_KEPT`: `"portfolio": ("url",)`, and `"url"` added to `"projects"`.
  - `IMPORT_PROMPT`: profile links (LinkedIn, a personal profile page) stay in contact;
    links to work the person shows (a portfolio, code repositories, a gallery, a blog,
    published work, online certificates) go in portfolio, each with the CV's own name
    for it; a project's own link in that project's url. Never invent a link.
  - `TRANSLATE_PROMPT` and `MIRROR_PROMPT`: "Keep every URL exactly as it is."; the
    portfolio's name and description are wording.
  - Versions: `cv-import-v3`, `cv-translate-v3`, `cv-mirror-v2`.

- [ ] **Step 4: Run** the five checks (CLAUDE.md). Expected: all clean.

- [ ] **Step 5: Commit** `feat(cv): portfolio items and project links in the master CV`.

### Task 2: Tailoring picks them

**Files:**
- Modify: `src/job_finder/cv/tailored.py` (`TailorAnswer.portfolio`,
  `TailoredCV.portfolio`, `TailoredProject.url`, `build_tailored`)
- Modify: `src/job_finder/cv/ai.py` (`TAILOR_PROMPT`: the portfolio rule)
- Test: `tests/test_tailor_checks.py`, `tests/test_tailor_ai.py`, `tests/factories.py`
  (`sample_tailor_answer()` picks portfolio `[0]`)

**Interfaces:**
- Consumes: `PortfolioItem`, `Project.url` (Task 1).
- Produces: `TailorAnswer.portfolio: list[int]`; `TailoredCV.portfolio:
  list[PortfolioItem] = []` (a default: not an AI schema, old saved rows load);
  `TailoredProject.url: str | None = None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_copies_portfolio_by_index():
    cv, problems = build_tailored(_answer(portfolio=[0]), sample_cv())
    assert problems == [] and cv.portfolio == [sample_cv().portfolio[0]]

def test_build_portfolio_may_be_empty():
    assert build_tailored(_answer(portfolio=[]), sample_cv())[0].portfolio == []

def test_build_reports_bad_portfolio_index():
    _, problems = build_tailored(_answer(portfolio=[7]), sample_cv())
    assert problems == ["portfolio: no item 7"]

def test_build_copies_project_url():
    cv, _ = build_tailored(sample_tailor_answer(), sample_cv())
    assert cv.projects[0].url == sample_cv().projects[cv.projects[0].source].url

def test_old_saved_tailored_cv_loads():
    raw = _built().model_dump()
    del raw["portfolio"]
    assert TailoredCV.model_validate(raw).portfolio == []

def test_prompt_picks_portfolio_without_writing_links():  # tests/test_tailor_ai.py
    assert "Portfolio: pick" in TAILOR_PROMPT
    assert "never write a link" in TAILOR_PROMPT
```

- [ ] **Step 2: Run** `uv run pytest tests/test_tailor_checks.py tests/test_tailor_ai.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** `build_tailored`: `_picked("portfolio", …)` as for
  qualifications, `moves["portfolio"]`; the project's `url` copied from its source.
  `TAILOR_PROMPT`, one rule in the "Allowed" style: "Portfolio: pick the items that show
  work this ad cares about, best first; none when none fits; never pick one only to fill
  the section. Links, names and descriptions are filled in by code: never write a link."

- [ ] **Step 4: Run** the five checks. Expected: clean.

- [ ] **Step 5: Commit** `feat(cv): tailoring picks portfolio items`.

### Task 3: The CV shows them

**Files:**
- Modify: `src/job_finder/cv/style.py` (`SECTIONS`, `_DEFAULT` and `_ACADEMIC` orders:
  `"portfolio"` right after `"projects"`)
- Modify: `src/job_finder/cv/render.py` (`HEADINGS`, `_data`, `href()`, `display_url()`)
- Modify: `src/job_finder/cv/template.typ` (the `portfolio` row; a project's link)
- Test: `tests/test_cv_render.py`, `tests/test_cv_style.py`

**Interfaces:**
- Consumes: `TailoredCV.portfolio`, `TailoredProject.url` (Task 2).
- Produces: `href(url: str) -> str` (the clickable target: `https://` added when there
  is no scheme); `display_url(url: str) -> str` (**your function**, below);
  `_data()["portfolio"]: list[{"name", "href", "shown", "description"}]`, each project
  gets `"href"` and `"shown"` (`""` when none).

- [ ] **Step 1: Write the failing tests**

```python
def test_portfolio_row_with_clickable_links():
    cv = sample_tailored()
    cv.portfolio = [PortfolioItem(name="Fotógaléria", url="www.example.hu/galeria/", description="Esküvői és portréfotók")]
    pdf, pages = _render(cv)
    text = _text(pdf)
    assert "PORTFÓLIÓ ÉS LINKEK" in text and "Fotógaléria" in text
    assert "example.hu/galeria" in text and "www." not in text
    links = [a["/A"]["/URI"] for p in PdfReader(io.BytesIO(pdf)).pages for a in p.get("/Annots", [])]
    assert "https://www.example.hu/galeria/" in links

def test_no_portfolio_no_row():
    assert "PORTFÓLIÓ" not in _text(_render()[0])

def test_long_link_stays_on_one_page():
    cv = sample_tailored()
    cv.portfolio = [PortfolioItem(name="Blog", url="https://example.com/" + "a" * 100, description=None)]
    assert _render(cv)[1] == 1

def test_href_adds_https_only_when_missing():
    assert href("github.com/szabo") == "https://github.com/szabo"
    assert href("http://example.hu") == "http://example.hu"

@pytest.mark.parametrize("url, shown", [
    ("https://github.com/szabo", "github.com/szabo"),
    ("http://www.example.hu/galeria/", "example.hu/galeria"),
    ("behance.net/szabo", "behance.net/szabo"),
    ("https://www.example.com/", "example.com"),
])
def test_display_url(url, shown):
    assert display_url(url) == shown
```

- [ ] **Step 2: Run** `uv run pytest tests/test_cv_render.py tests/test_cv_style.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement** `href()`, the headings, `_data`, `style.py` and the
  template row: the 31 mm column like Nyelvek, the name in bold on the left; on the
  right `link(x.href, x.shown)` in the accent colour, the description in grey under it.
  A long `shown` must be able to break (Typst: allow breaks after `/` with
  `x.shown.replace("/", "/\u{200B}")` in the template, or the same in `_data`). A
  project with a link shows `shown` as a link under its tools line.

- [ ] **Step 3b (your function): `display_url(url: str) -> str` in `render.py`.**
  Signature, docstring and the tests above are ready; the body is yours (5–8 lines).
  What it does: the address as a person reads it on paper: without `https://` or
  `http://` at the front, without `www.`, without a `/` at the end.

- [ ] **Step 4: Run** the five checks. Expected: clean.

- [ ] **Step 5: Commit** `feat(cv): the portfolio row and project links on the CV`.

### Task 4: The web pages (and what the app gets)

**Files:**
- Modify: `src/job_finder/web/cv.py` (`_SECTIONS["portfolio"]`, `item_lines`)
- Modify: `src/job_finder/web/strings/en.toml` (`cv.section.portfolio`,
  `cv.field.url`)
- Modify: `src/job_finder/web/tailored.py` (the check screen's `builders["portfolio"]`)
- Test: `tests/test_cv_web.py`, `tests/test_tailored_web.py`

**Interfaces:**
- Consumes: Tasks 1–3.

- [ ] **Step 1: Write the failing tests**

```python
def test_cv_view_has_portfolio_section(client, db_path):  # tests/test_cv_web.py
    # a stored approved sample_cv() as the neighbouring tests set it up
    sections = client.get("/api/cv/view").json()["cvs"][0]["sections"]
    portfolio = next(s for s in sections if s["name"] == "portfolio")
    assert portfolio["title"] == "Portfolio & links"
    assert portfolio["items"][0]["title"] == sample_cv().portfolio[0].name

def test_add_portfolio_item_refuses_bad_link(client, db_path):
    # POST /api/cv/{id}/add for section "portfolio" with url "javascript:x" → 422 and
    # the bad_value_text message, as test_edit_field_and_bad_value_422 does for a date.

def test_check_screen_lists_picked_portfolio(client, db_path):  # tests/test_tailored_web.py
    # A tailored CV with portfolio [0]: the check screen has a "portfolio" section whose
    # item title is the name and whose line is display_url(url).
```

Use the fixtures and POST helpers the neighbouring tests in these files use; the
second and third test follow their closest existing twin (an add with a bad date; the
qualifications item on the check screen).

- [ ] **Step 2: Run** the two test files. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** `item_lines("portfolio", item)` → `(name, url)`; the
  strings; `builders["portfolio"]` → `item(f"portfolio[{i}]", p.name, display_url(p.url), [])`.

- [ ] **Step 4: Run** the five checks and `uv run pytest tests/e2e -m e2e`. Expected: clean.

- [ ] **Step 5: Commit** `feat(web): the portfolio section on the Master CV and check pages`.

### Task 5: Live checks, Android, deploy, docs

- [ ] **Step 1: Preview.** The made-up person (scratch `fake.py`) gets two portfolio
  items (a gallery and a web page) and a project link; render; the author looks at it in
  the browser. Also `local/preview_cv.py` on the author's saved jobs.
- [ ] **Step 2: Android check (app repo `job-finder-android`).** Find the app's JSON
  setup (`Json { … }`): `ignoreUnknownKeys = true` must be set, or the new `portfolio`
  and `url` keys break the Master CV screen. Then on the phone, against a dev server:
  the section shows, opens, edits. If the app needs code, it becomes its own step plan
  (the author's rule: web first, then Android).
- [ ] **Step 3: Import check.** One real import call with a small made-up CV text that
  has a LinkedIn and a gallery link: LinkedIn lands in contact, the gallery in
  portfolio. (Catches "grammar too large" too.)
- [ ] **Step 4: Deploy** with the author, one step at a time
  (`docs/plan-deploy-asus.md`): backup, pull, restart web and worker; no migration.
  Record the rollback target.
- [ ] **Step 5: Docs.** `docs/history.md` entry; `docs/architecture.md` (`cv/` line:
  portfolio); `docs/roadmap.md` §8 (the master CV to-do: the author adds portfolio items);
  CLAUDE.md's "written by me" list (`display_url()`) once written.

## Log

Deployed 2026-11-11 (`8695ddd`, then the summary fixes up to `e50ecbc`; history 2026-11-11). Rulings made while building, from the ledger:

- Ruling: display_url() is the author's "your function" (CLAUDE.md) — the run pauses after Task 3's stub for the author to write it — cost if wrong: none, it is the author's rule.
- Task 1: Ruling: the web labels (cv.section.portfolio, cv.field.url, _SECTIONS, _FIELDS) moved from Task 4 into Task 1 — the generic web pages read MasterCV.model_fields and broke without them — cost if wrong: none, Task 4 keeps item_lines and the check screen.
- Task 2: Ruling: RUF012 slipped into b5e7b5c (ruff ran but the && chain did not stop); fixed in the next commit with Field(default_factory=list) — cost if wrong: none.
- Task 3: Ruling: no zero-width spaces after '/' in links (plan step 3) — they leaked into the PDF text (copying a link copies them); Typst already breaks after '/' (checked with a 100-char link) — cost if wrong: a single 100+ char run without '/' or '-' could overflow.
- Task 3: Ruling: display_url() written by Claude at the author's request ('can u do it') — not on CLAUDE.md's 'written by me' list (as long_date) — cost if wrong: none.
- Task 4: Ruling: href()/display_url() moved from cv/render.py to a new stdlib-only cv/links.py — the web app may not import cv.render (CLAUDE.md, enforced by a test) and the check screen needs display_url — cost if wrong: one module more.
- Final: Ruling: the AI may pick portfolio items for a section set that leaves the section out — nothing is shown — cost if wrong: none.
