# Phase 9d: the CV photo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-10-28 · **Spec:** this plan's "What we agreed" (approved in chat on 2026-10-28).
It fills the empty round photo slot of 9c's look B (`docs/plan-phase-9c-tailored-cv.md`,
Log, "New look").

**Goal:** you set your photo on the Me page (Edit, Remove), and every tailored CV PDF made
after that has it in the round slot.

**Architecture:** migration 0011 puts the photo on the account's `profiles` row. The
browser crops and shrinks the chosen picture (canvas → a 600 × 600 JPEG) and sends it as
base64 in JSON, so the CSRF rule (JSON-only POSTs) stays as it is. The web app checks it
and stores it. The worker reads it each time it calls `render_pdf()`. PDFs that are
already saved are left alone.

**Tech Stack:** Python 3.12, SQLite, FastAPI + Jinja2 + plain JS (canvas,
`createImageBitmap`), Typst (already there), pytest. No new dependency.

## What we agreed

- **Me page, in the "CV" card:** a round preview (or an empty circle), **Edit** (the
  phone's picker: gallery or camera), **Remove** (back to no photo). You can change it
  any time.
- **Used when a CV is made:** the worker takes the photo you have *at that moment*.
  PDFs already made keep the photo they were made with, or none.
- One photo per account, private to it. Not in the repo, not in a file: in the DB (so the
  backup has it).
- My calls: JPEG or PNG. The centre is cropped to a square and shrunk in the browser, so
  any phone photo works. The server takes at most 1 MB. **Change from the chat:** the
  chat said "up to about 5 MB". That limit is gone because the browser shrinks the
  picture first, so a big phone photo is fine.
- Not in this plan: the Android app (part 4), cropping it yourself, more than one photo.

## Global Constraints

- The five checks (`CLAUDE.md`) pass before every commit.
- Schema change only as `db/migrations/0011_photo.sql`. Only the CLI migrates. No `;`
  inside strings (the runner splits on `;`).
- Web app rules unchanged: login, JSON + same-site POSTs, `query_only` GETs, each account
  sees only its own photo. The web app still never imports `cv.render`, `typst` or
  `worker` (`COSTLY` in `tests/test_web.py`).
- The photo is personal data. Replacing or removing it runs under `PRAGMA secure_delete = ON`
  and is followed by a WAL checkpoint (`empty_wal()` in `web/app.py`, as undo does).
- `MAX_PHOTO_BYTES = 1_000_000` (the decoded bytes). Browser output: 600 × 600 px,
  `image/jpeg`, quality 0.85.
- Tests use made-up pictures only (`sample_png()`, the 1 × 1 PNG now in
  `tests/test_cv_render.py`, moves to `tests/factories.py`).
- UI strings go in `web/strings/en.toml`. JS is linked through `static_url()`. `sw.js` is
  unchanged (it caches only `offline.html`; `/me/photo` is `no-store`).

## Review Focus

1. **Bytes that look like a JPEG/PNG but Typst can't read** (a cut-off upload): the CV is
   still made, without the photo, and the worker logs a warning. Test in Task 2.
2. **Another account, or an account with no photo, opens `/me/photo`**: each sees only its
   own photo. With none, it's a 404 and the page shows the empty circle. Test in Task 3.
3. **Remove or replace leaves a copy behind**: after the request, the old bytes are in
   neither the `.db` nor its `-wal` file. Test in Task 3.
4. **A body that isn't base64, or is over the limit**: 422 or 413 with the
   `photo.error.*` text, and the stored photo is unchanged. Tests in Task 3.
5. **A 12 MP phone photo, turned sideways by EXIF, or a file the browser can't open**
   (HEIC, a PDF): the first arrives upright as a ≤ 600 px JPEG, the second shows
   `photo.error.unreadable` and sends nothing. Manual check in Task 4 (the JS has no unit
   tests in this repo).

## Files

- Create `src/job_finder/db/migrations/0011_photo.sql`, `src/job_finder/cv/photo.py`
  (web-safe), `src/job_finder/web/static/photo.js`, `tests/test_cv_photo.py`.
- Modify `src/job_finder/db/accounts.py`, `src/job_finder/worker.py`,
  `src/job_finder/web/app.py`, `web/templates/me.html`, `web/strings/en.toml`,
  `web/static/app.css`, `tests/factories.py`, `tests/test_cv_render.py`, `tests/test_db.py`
  (version 11), `tests/test_worker.py`, `tests/test_tailored_web.py`.
- Docs: `docs/architecture.md`, `docs/usage.md`, `docs/history.md`, `CLAUDE.md`, this
  plan's Log.

---

### Task 1: Store the photo per account

**Files:**
- Create: `src/job_finder/db/migrations/0011_photo.sql`, `src/job_finder/cv/photo.py`,
  `tests/test_cv_photo.py`
- Modify: `src/job_finder/db/accounts.py`, `tests/factories.py`, `tests/test_cv_render.py`,
  `tests/test_db.py`

**Interfaces:**
- Produces (`cv/photo.py`): `MAX_PHOTO_BYTES = 1_000_000`;
  `photo_problem(data: bytes) -> str | None` (**your function**).
- Produces (`db/accounts.py`): `photo_of(conn, profile_id: int) -> bytes | None`;
  `photo_at(conn, profile_id: int) -> str | None` (ISO time of the last change, used to
  cache-bust the preview); `set_photo(conn, profile_id: int, data: bytes | None, *, at: datetime) -> None`
  (`None` removes; sets `photo_at` to `None` too; runs `PRAGMA secure_delete = ON` first.
  The caller commits and checkpoints).
- Produces (`tests/factories.py`): `sample_png(grey: int = 128) -> bytes`, a valid 1 × 1
  grey PNG built with `struct` + `zlib` (IHDR, IDAT, IEND, CRCs by `zlib.crc32`), so
  tests can make two different valid photos.

- [ ] **Step 1: Migration.** `0011_photo.sql` (comment line first, as in 0008):
  `ALTER TABLE profiles ADD COLUMN photo BLOB` and `ALTER TABLE profiles ADD COLUMN photo_at TEXT`.
- [ ] **Step 2: Failing tests.** In `tests/test_db.py` the version is 11 (both places) and
  `photo`, `photo_at` are in the `profiles` columns. Replace `_png()` in
  `tests/test_cv_render.py` with `sample_png()` from `tests/factories.py`. In `tests/test_cv_photo.py`:
  - `test_jpeg_ok`: `photo_problem(b"\xff\xd8\xff" + b"x" * 100) is None`
  - `test_png_ok`: `photo_problem(sample_png()) is None`
  - `test_empty`: `photo_problem(b"") == "photo.error.type"`
  - `test_other_type`: `photo_problem(b"GIF89a" + b"x" * 100) == "photo.error.type"`
  - `test_too_big`: `photo_problem(b"\xff\xd8\xff" + b"x" * MAX_PHOTO_BYTES) == "photo.error.too_big"`
  - `test_exactly_max_ok`: `photo_problem(b"\xff\xd8\xff" + b"x" * (MAX_PHOTO_BYTES - 3)) is None`
  - `test_set_get_remove`: two accounts; `set_photo(conn, 1, sample_png(), at=NOW)` →
    `photo_of(conn, 1) == sample_png()`, `photo_at(conn, 1) == NOW.isoformat(timespec="seconds")`,
    `photo_of(conn, 2) is None`; `set_photo(conn, 1, None, at=NOW)` → both `None`.
- [ ] **Step 3: Run** `uv run pytest tests/test_cv_photo.py tests/test_db.py tests/test_cv_render.py`.
  Expected: FAIL (no module `job_finder.cv.photo`, version 10).
- [ ] **Step 4: Write `cv/photo.py`** with the docstring and
  `raise NotImplementedError  # your function` as the body of `photo_problem`. The docstring
  says: `None` when `data` starts with the JPEG mark (`FF D8 FF`) or the PNG mark
  (`89 50 4E 47 0D 0A 1A 0A`) and is at most `MAX_PHOTO_BYTES` long; else the error key.
  The type check comes first, so `b""` is `photo.error.type`. Then the `db/accounts.py`
  functions (same style as `cv_after_like` and `set_cv_after_like`).
- [ ] **Step 5: The author writes `photo_problem()`.** Run the Step 3 command. Expected: PASS.
- [ ] **Step 6: Commit** — `feat(db): a CV photo per account (schema 11)`.

### Task 2: The worker puts the photo in the PDF

**Files:**
- Modify: `src/job_finder/worker.py`, `tests/test_worker.py`

**Interfaces:**
- Consumes: `photo_of()` (Task 1), `render_pdf(..., photo=...)` (exists).
- Produces: `_draw(cv: TailoredCV, contact: Contact, *, language: str, sections: SectionSet, photo: bytes | None) -> tuple[bytes, int]`
  in `worker.py`: tries `render_pdf` with the photo. On `typst.TypstError`, when a photo
  was given, it logs a warning (`"photo unreadable, CV made without it"`, profile id, no
  bytes) and renders again with `photo=None`. Both `render_pdf` calls (the draft in the
  tailor try, and `_render`) go through `_draw` with `photo_of(conn, request.profile_id)`
  read just before.

- [ ] **Step 1: Failing tests** in `tests/test_worker.py` (with the `_liked`, `_tailor` and
  `_rendering` helpers):
  - `test_tailor_draft_has_photo`: `set_photo(db, a, sample_png(), at=NOW)`, then
    `_tailor(...)`; patch `job_finder.worker.render_pdf` with a wrapper that records the
    `photo` keyword and calls the real one → the recorded value is `sample_png()`.
  - `test_render_uses_latest_photo`: set `sample_png()`, tailor; set `sample_png(grey=40)`,
    queue a render → the render gets the second one.
  - `test_no_photo_none`: no photo → the recorded `photo` is `None`.
  - `test_bad_photo_still_makes_cv`: `set_photo(db, a, b"\xff\xd8\xff" + b"junk" * 10, at=NOW)`,
    then a render → status `approved`, `has_pdf` is True, and `caplog` has the warning.
- [ ] **Step 2: Run** `uv run pytest tests/test_worker.py -k photo`. Expected: FAIL.
- [ ] **Step 3: Implement `_draw`** and use it in both places.
- [ ] **Step 4: Run** `uv run pytest tests/test_worker.py`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(worker): the CV gets the account's photo`.

### Task 3: The web side (Me page, upload, preview)

**Files:**
- Create: `src/job_finder/web/static/photo.js`
- Modify: `src/job_finder/web/app.py`, `web/templates/me.html`, `web/strings/en.toml`,
  `web/static/app.css`, `tests/test_tailored_web.py`

**Interfaces:**
- Consumes: `photo_problem`, `MAX_PHOTO_BYTES` (Task 1), `photo_of`, `photo_at`,
  `set_photo` (Task 1).
- Produces:
  - `GET /me/photo` → the bytes; `media_type` `image/png` if they start with the PNG mark,
    else `image/jpeg`; `Cache-Control: no-store`. No photo → 404.
  - `POST /api/me/photo`, body `PhotoIn(data: str)` (base64, no `data:` prefix;
    `Field(max_length=1_400_000)`) → `PhotoOut(photo_at: str | None)`. Errors: base64 fails
    (`b64decode(validate=True)`) or the type is wrong → 422 with `t("photo.error.type")`;
    too big → 413 with `t("photo.error.too_big")`. Then `empty_wal()`.
  - `POST /api/me/photo/remove` (body `{}`) → `PhotoOut(photo_at=None)`, then `empty_wal()`.
  - `me.html` gets `photo_at` in the context.

- [ ] **Step 1: Failing tests** in `tests/test_tailored_web.py`:
  - `test_photo_upload_and_get`: POST `{"data": b64(sample_png())}` → 200, `photo_at` is set;
    `GET /me/photo` → 200, `image/png`, body `== sample_png()`, `no-store`.
  - `test_photo_other_account`: account 1 uploads; with `OTHER`, `GET /me/photo` → 404.
  - `test_photo_not_base64`: `{"data": "%%%"}` → 422, the stored photo is unchanged.
  - `test_photo_wrong_type`: `b64(b"GIF89a...")` → 422, the body has `t("photo.error.type")`.
  - `test_photo_too_big`: `b64(b"\xff\xd8\xff" + b"x" * MAX_PHOTO_BYTES)` → 413.
  - `test_photo_remove_leaves_no_copy`: upload a JPEG-marked blob with a unique marker
    (`b"\xff\xd8\xffMARKER-9d" + b"x" * 5000`), remove → `GET /me/photo` is 404, and
    `MARKER-9d` is in neither `db_path.read_bytes()` nor the `-wal` file (if it exists).
    The same for a replace (upload a second photo).
  - `test_photo_form_post_refused`: a POST without the JSON content type → 415 (the
    existing rule, now pinned for this route).
  - `test_me_shows_photo`: with a photo, `/me` has `img.me-photo` whose `src` starts with
    `/me/photo?v=`; without one, an empty `.me-photo--empty` and no Remove button.
- [ ] **Step 2: Run** `uv run pytest tests/test_tailored_web.py -k photo`. Expected: FAIL.
- [ ] **Step 3: Routes** in `app.py`, next to `/api/settings`.
- [ ] **Step 4: Me page.** In the "CV" card, above the switch: the preview (`img.me-photo`
  or `span.me-photo.me-photo--empty`, round, 64 px), the title `me.photo` and the sub
  `me.photo_sub`, buttons **Edit** (`data-photo-edit`) and **Remove** (`data-photo-remove`,
  only when there is a photo), a hidden `<input type="file" accept="image/jpeg,image/png,image/*" data-photo-input>`,
  and `<p class="jf-item__sub" role="status" data-photo-message>`. `photo.js` (linked in
  `head` through `static_url()`):
  `createImageBitmap(file)` (it turns the picture upright from EXIF) → draws the centre
  square on a 600 × 600 canvas → `toBlob("image/jpeg", 0.85)` → base64 → POST →
  `location.reload()` on success. If decoding fails, it shows `photo.error.unreadable` and
  sends nothing. A server error shows the response text. The texts reach JS as `data-`
  attributes on the card, as on the other pages. Strings: `me.photo = "Photo"`,
  `me.photo_sub = "Used on the CVs made from now on."`, `me.photo_edit = "Edit"`,
  `me.photo_remove = "Remove"`, `photo.error.type = "Pick a JPEG or PNG picture."`,
  `photo.error.too_big = "This picture is too big (over 1 MB)."`,
  `photo.error.unreadable = "This picture can't be opened. Try another one."`.
- [ ] **Step 5: Run** the five checks. Expected: all clean.
- [ ] **Step 6: Commit** — `feat(web): set the CV photo on the Me page`.

### Task 4: Try it, docs, deploy

**Files:**
- Modify: `docs/architecture.md` (`cv/photo.py`, the photo columns, the routes),
  `docs/usage.md` (Me → Photo), `CLAUDE.md` ("Where we are"), `docs/history.md`, this
  plan's Log.

- [ ] **Step 1: Try it on the dev PC** (the 9c Log's local proxy, for the login header):
  a big phone photo taken sideways goes in upright; a PDF from the picker shows the error;
  Remove → empty circle; a new tailored CV has the photo; an older approved PDF doesn't.
  Write the result in the Log.
- [ ] **Step 2: Update the docs** as listed. Commit and push — `docs: the CV photo (9d)`.
- [ ] **Step 3: Deploy** (the author, on the Asus, one step at a time, following
  `docs/plan-deploy-asus.md`): backup → `git pull` → `uv sync --frozen` → `job-finder init`
  (migrates to 11) → restart `job-finder-worker` and `job-finder-web`. Record the rollback
  target (`26548d8` + the schema-10 backup) in `docs/history.md`.

## Log

- **Task 1:** `photo_problem()` was written by Claude at the author's request (so it is
  not in `CLAUDE.md`'s list).
- **Task 2:** the "photo unreadable" warning has no profile id (`_draw()` gets no request).
- **Task 3:** `photo.js`'s text comes from the `[js]` strings (`jfText`), as in the other
  scripts, not from `data-` attributes. `GET /me/photo` without a photo is a 404 with
  `photo.none`.
- **Final review** (fresh reviewer, `26548d8..cd2c586`): 0 Critical, 1 Important, fixed
  in `bcefb08`: Approve used the PDF drawn at draft time, so a photo set (or removed)
  after the like was missing. Now `photo_at` records every change, a removal too
  (`has_photo()` says whether one is stored), and Approve draws the PDF again when the
  photo changed after the draft. Deferred minors:
  - a canvas failure (`getContext` null on a low-memory phone) shows the "offline" text
    instead of `photo_unreadable`;
  - EXIF orientation relies on `createImageBitmap`'s default (current Chrome applies it):
    check with a sideways photo;
  - a decoded body just over ~1.05 MB gets pydantic's 422 (its `detail` is a list) instead
    of the 413 text; `photo.js` never sends that much, the Android app might;
  - no check of the pixel size: a crafted image with huge dimensions could make Typst use
    a lot of memory (the account's own upload only);
  - the warning fires for any Typst error while a photo is set: log Typst's message;
  - `test_bad_photo_still_makes_cv` covers the approve render, not the draft.
