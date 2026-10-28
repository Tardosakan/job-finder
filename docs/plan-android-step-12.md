# Android step 12: the CV in the app (part 4) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the master CV, the photo and the tailored CVs move into the Android app: review
and approve on the phone, a notification when a CV is ready, the approved PDF in Android's
file picker. Also the author's seven fixes (headline, sections, back, one transition, no
score, a calmer Saved).

**Architecture:** the server gains a few read-only JSON shapes (the web's section views as
JSON, the CV state on each Saved row) and a new CV headline; everything else uses the API
the web already calls. The app gets a `CvRepository`, one shared collapsible-sections
component, three new screens (Master CV, Photo, Check CV) on the back stack, a WorkManager
job that polls and notifies, and a `DocumentsProvider`.

**Tech stack:** server: Python, FastAPI, pydantic, Typst (as now). App: Kotlin, Compose,
Navigation 3, Hilt, Retrofit (as now); new: **WorkManager** + **androidx.hilt:hilt-work**,
**androidx.exifinterface** (each at the newest stable release on Maven Central on the day
it is added, written into `libs.versions.toml` and the Log).

**Spec:** `docs/superpowers/specs/2026-10-28-cv-in-android-app-design.md`.

## Decided with the author (2026-10-28)

1. **One plan, one run:** all of it, built in one go.
2. **Claude writes all of it**, the "your function" parts included (none are marked).
3. The seven fixes and the four calls listed in the spec ("Settled after the builder
   check").

## Claude's calls (in this plan)

4. **The server draws the sections, the app shows them.** `GET /api/cv/view` and
   `GET /api/tailored/{id}/view` send the web's `SectionView`s as JSON (labels, values,
   flags, marks already worked out), so the app has no copy of the CV's field rules.
5. **Saved rows carry their CV** (`SavedRowOut.cv`): one call fills Saved, the poller and
   the file picker.
6. **The score leaves the app's screens only.** The DTOs drop the field (the server keeps
   sending it); the detail's reasons keep their text and up/down colour, not the numbers.
7. **Icons are vector drawables** copied from Material Symbols into `res/drawable/`
   (no `material-icons-extended` dependency).
8. **Notification permission** (Android 13+) is asked the first time the app opens after
   this update; a "no" is respected (no second ask), and the app works without it.

## Global constraints

- This repo's five checks before every server commit; the app's
  `cmd.exe /c gradlew.bat spotlessCheck lintDebug testDebugUnitTest assembleDebug` →
  `BUILD SUCCESSFUL` before every app commit. Git for the app only from WSL.
- Made-up CVs, photos and jobs in every test; never a real one, in either repo.
- The web app's rules: no new import of `worker`, `cv.render`, `cv.pdf`, `cv.ai`; the new
  routes are GETs (`query_only`); POSTs stay JSON.
- No CV file on the phone after use: the picker's copy is deleted on close; the photo's
  crop works in memory.
- No score number on any app screen.
- The tailnet name in neither repo.

## Review focus

1. **A picked PDF that never closes** (the uploading app crashes, or keeps it open) →
   the cache folder is wiped on the provider's and the app's start (Task 10's
   `wipesLeftoversOnCreate`).
2. **A big sideways phone photo** → upright after the crop, under 1 MB (Task 7's
   `rotatesByExif` and `staysUnderLimit`).
3. **A CV that changes while its screen is open** (the worker finishes, a render ends) →
   the Check screen and Master CV reload while a request is open (Tasks 6, 8: the
   `pollsWhileOpen` tests).
4. **The same news twice** (the worker runs every 15 min and the app opens) → the
   watcher remembers what it already said (Task 9's `saysEachChangeOnce`).
5. **An ad title that is all tail** ("(m/f/d)", "- Budapest") → falls back to the first
   job's title, never an empty headline when a job exists (Task 1).

---

### Task 1 (server): the headline is the job applied for

**Files:**
- Create: `src/job_finder/cv/headline.py`, `tests/test_cv_headline.py`
- Modify: `src/job_finder/cv/render.py` (`_data`, `render_pdf`), `src/job_finder/worker.py`
  (`_attempt`, `_render`, `_draw`), `tests/test_cv_render.py`, `tests/test_worker*.py`

**Interfaces:**
- Produces: `short_title(title: str) -> str`;
  `render_pdf(..., headline: str | None = None)`; `_data(..., headline: str | None)`.

- [ ] **Step 1: Tests for `short_title`** (`tests/test_cv_headline.py`), each one case:
  `"Junior SOC Analyst (m/f/d)" → "Junior SOC Analyst"`;
  `"IT Support Specialist - Budapest" → "IT Support Specialist"`;
  `"Helpdesk munkatárs | hibrid" → "Helpdesk munkatárs"`;
  `"Rendszergazda (f/m/x) – Budaörs, hybrid" → "Rendszergazda"`;
  `"(m/f/d)" → ""`; a 120-character title → cut at a word, at most 60 characters, no
  trailing punctuation; `"  Junior   GRC  " → "Junior GRC"`.
- [ ] **Step 2: Run** `uv run pytest tests/test_cv_headline.py` → fails (no module).
- [ ] **Step 3: `short_title(title: str) -> str`**: drop bracketed gender tags
  (`(m/f/d)`, `(f/m/x)`, `(m/w/d)`, `(h/n)`…), then everything after the first ` - `,
  ` – `, ` | ` or `, ` that follows the role; squeeze spaces; cut to 60 at a word.
- [ ] **Step 4: Render tests** in `tests/test_cv_render.py`: rename
  `test_headline_is_the_first_job_title` → `test_headline_falls_back_to_first_job`
  (`headline=None` and `headline=""` → first job's title; no jobs → `""`); add
  `test_headline_is_the_job_applied_for` (`_data(..., headline="Junior SOC Analyst")` →
  that text).
- [ ] **Step 5: Worker tests:** `test_tailor_headline_from_ad_title` and
  `test_render_headline_from_ad_title`: a fake posting titled
  `"Junior SOC Analyst (m/f/d)"` → `render_pdf` is called with
  `headline="Junior SOC Analyst"` (patch `render_pdf` and record its kwargs).
- [ ] **Step 6: Implement:** `_data` takes `headline`, uses it when non-empty, else the
  first job's title. `render_pdf` passes it through. The worker reads the posting's title
  by `decision_id` (one query, beside the existing one in `_tailor`; in `_render` by
  `stored.decision_id`), runs `short_title`, and `_draw` passes it on both calls.
- [ ] **Step 7: Run** the five checks → clean. **Commit:**
  `feat(cv): the headline is the job applied for`.

### Task 2 (server): JSON for the app (sections, the Saved row's CV)

**Files:**
- Modify: `src/job_finder/web/cv.py`, `src/job_finder/web/tailored.py`,
  `src/job_finder/web/api.py`, `src/job_finder/web/app.py`
- Test: `tests/test_web_cv.py`, `tests/test_web_tailored.py`, `tests/test_web_api.py`
  (the existing files for these routes)

**Interfaces:**
- Produces (JSON, snake_case as everywhere):
  - `GET /api/cv/view` → `CvViewOut { state: CvStateOut, cvs: [ { id, language, status,
    sections: [SectionOut] } ] }`, `SectionOut { name, title, removable, flag,
    items: [ { path, fields: [ { path, label, kind, value, choices, flag } ] } ] }`
    (`value`: string, list of strings, bool or null).
  - `GET /api/tailored/{id}/view` → `TailoredViewOut { out: TailoredOut,
    sections: [ { name, title, items: [ { path, head, sub, removable, marks: [MarkViewOut],
    fields: [ { path, label, kind, value, marks } ] } ] } ], other: [MarkViewOut] }`,
    `MarkViewOut { path, zone, text, detail, kind, notes, confirmed }`.
  - `SavedRowOut.cv: SavedCv` with a new `SavedCv.pdf_name: str | None` (the
    `pdf_filename()` name, only when `stage == "approved"`).

- [ ] **Step 1: Tests:** `test_api_cv_view_matches_page` (an imported test CV → the same
  section names, in order, and the same flags as `cv_sections()`);
  `test_api_tailored_view_has_marks` (a draft with one yellow and one red mark → each
  under its field, `other` empty); `test_api_tailored_view_404` (another account's id);
  `test_saved_row_carries_cv` (no request → `stage "none"`; an approved CV →
  `pdf_name == "CV - Minta Kft - Junior SOC Analyst.pdf"`; a draft → `pdf_name None`);
  both views open the DB `query_only` (the existing helper that checks this for GETs).
- [ ] **Step 2: Run** → fail (404 / missing field).
- [ ] **Step 3: Implement:** pydantic models mirroring the dataclasses (one
  `model_validate(dataclasses.asdict(view))` per view, so the HTML path stays untouched);
  the two routes beside `api_cv` and `api_tailored_one`; `saved_out()` takes the
  `saved_cvs()` map (move `saved_cvs` out of `create_app`'s closure only if needed).
- [ ] **Step 4: Run** the five checks → clean. **Commit:**
  `feat(api): CV sections and the Saved row's CV as JSON`.

### Task 3 (app): one transition, no score, Saved's CV corner

**Files:**
- Modify: `navigation/AppNav.kt`, `data/network/SavedDto.kt`, `data/network/FeedDto.kt`,
  `data/network/JobDetailDto.kt`, `data/FeedRepository.kt`, `model/SavedJob.kt`,
  `model/Job.kt`, `model/JobDetail.kt`, `ui/saved/SavedRow.kt`, `ui/saved/SavedScreen.kt`,
  `ui/saved/SavedViewModel.kt`, `ui/feed/JobCard.kt`, `ui/feed/JobRow.kt`,
  `ui/detail/JobDetailScreen.kt`, `data/SampleJobs.kt`, `res/values/strings.xml`
- Create: `navigation/Transitions.kt`, `model/CvState.kt`, `res/drawable/ic_cv_*.xml`
- Delete: `ui/feed/ScoreText.kt` (and `Score.kt`'s number helpers if nothing else uses
  them; `scoreColor`/`ScoreSign` stay for the reasons)
- Test: `ui/saved/SavedScreenTest.kt`, `ui/feed/FeedScreenTest.kt`,
  `ui/detail/JobDetailScreenTest.kt`, `data/FeedRepositoryTest.kt`

**Interfaces:**
- Produces: `enum class CvStage { NONE, MAKING, READY, RENDERING, APPROVED, FAILED, SENT }`
  (`queued`/`working` → `MAKING`, `draft` → `READY`, `failed`/`refused` → `FAILED`,
  unknown → `NONE`); `data class CvState(val stage: CvStage, val text: String?,
  val tailoredId: Long?, val pdfName: String?)`; `SavedJob.cv: CvState`;
  `appTransitions` (the one `transitionSpec`/`popTransitionSpec`/
  `predictivePopTransitionSpec` set NavDisplay uses).
- Produces (callbacks on `SavedScreen`): `onMakeCv(decisionId: Long)`,
  `onCheckCv(tailoredId: Long)`.

- [ ] **Step 1: Tests:** `noScoreOnSavedRow`, `noScoreOnCard`, `noScoreOnRow`,
  `noScoreOnDetail` (no node with the sample's score text, e.g. `"+42"`);
  `cvCornerIconPerStage` (each stage → its content description, `NONE` → none);
  `makeCvButtonForNoneAndFailed` (tap → `onMakeCv(decisionId)`; label "Try again" when
  `FAILED`); `checkCvButtonWhenReady` (tap → `onCheckCv(tailoredId)`; also "View CV" for
  `APPROVED`); `noCvButtonsWhenApplied`; `FeedRepositoryTest.savedRowCvStages` (each wire
  stage maps as above).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Saved row: title and meta, the CV icon top right (24 dp,
  content description from strings: "CV being made", "CV ready to check", "CV approved",
  "CV failed: …"), one button row under it ("Mark applied" and the CV button) with full
  touch size. `SavedViewModel` reloads every 10 s while any row is `MAKING` or
  `RENDERING`, and `makeCv()` calls `POST api/decisions/{id}/cv` (add to `FeedApi`).
  `appTransitions`: forward = slide in from the right, back (button, arrow and
  predictive gesture) = slide out to the right, 300 ms, for every entry.
- [ ] **Step 4: Run** the app checks → `BUILD SUCCESSFUL`. **Commit:**
  `feat: one transition, no score, the CV on Saved rows`.

### Task 4 (app): the CV data layer

**Files:**
- Create: `data/CvRepository.kt`, `data/network/CvApi.kt`, `data/network/CvDto.kt`,
  `model/Cv.kt`; `test/…/data/FakeCvApi.kt`, `test/…/data/CvRepositoryTest.kt`
- Modify: `di/AppModule.kt` (provide `CvRepository?` from the same Retrofit base URL)

**Interfaces:**
- Produces `CvApi` (Retrofit): `cvView(): CvViewDto` (`GET api/cv/view`),
  `importCv(body: ImportInDto): RequestDto` (`POST api/cv/import`, `{filename,
  pdf_base64}`), `cvField(id, FieldInDto)`, `cvRemove(id, PathInDto)`, `cvApprove(id)`
  (the `api/cv/{id}/…` routes), `tailoredView(id): TailoredViewDto`,
  `tailoredField/Remove/Confirm/Approve(id, …): TailoredOutDto`, `tailoredStates():
  List<TailoredStateDto>` (`GET api/tailored`), `photo(): ResponseBody`
  (`GET me/photo`, 404 = none), `setPhoto(PhotoInDto)` (`{data}` base64),
  `removePhoto()`, `pdf(id): ResponseBody` (`GET cv/tailored/{id}/pdf`).
- Produces models: `CvSection(name, title, removable, flag, items: List<CvItem>)`,
  `CvItem(path, head, sub, removable, fields: List<CvField>, marks: List<Mark>)`,
  `CvField(path, label, kind: FieldKind, value: FieldValue, choices, flag,
  marks)`, `sealed interface FieldValue { Text, Lines, Check, Empty }`,
  `Mark(path, zone: Zone, text, detail, notes, confirmed)`, `MasterCv(id, language,
  status, sections)`, `MasterCvState(cvs, requests: List<CvRequest>)`,
  `CvRequest(id, kind, open, message)`, `TailoredCv(id, decisionId, status, title,
  company, url, canApprove, problems: List<String>, sections, other: List<Mark>)`.
  Both views map to the same `CvSection` (master items get `head = ""`, no marks).
- Produces `CvRepository` with one suspend function per API call, returning the models.

- [ ] **Step 1: Tests** (`CvRepositoryTest`, with a `FakeCvApi`, as `FeedRepositoryTest`):
  `masterViewMapsFieldKinds` (text, lines, check, choice, null → `Empty`);
  `tailoredViewKeepsMarksOnFields`; `unknownZoneIsRed` (a newer server's zone blocks
  rather than slips by); `importSendsBase64` (bytes → the DTO's base64, no line breaks).
- [ ] **Step 2: Run** → fail. **Step 3: Implement.** `value` decodes through a small
  `JsonElement` → `FieldValue` function. **Step 4: Run** the app checks. **Commit:**
  `feat: the CV data layer`.

### Task 5 (app): the shared sections component

**Files:**
- Create: `ui/cv/CvSections.kt`, `ui/cv/FieldEditor.kt`; `test/…/ui/cv/CvSectionsTest.kt`

**Interfaces:**
- Produces `@Composable fun CvSections(sections: List<CvSection>, open: String?,
  onToggle: (String) -> Unit, item: @Composable (CvItem) -> Unit)`: one card per section,
  closed by default; the closed card shows the title, `sectionSummary()` and a ⚠ mark
  when `flag != null` or any item has a field flag or an unconfirmed mark (🔴 red, 🟡
  amber). Opening one closes the others.
- Produces `fun sectionSummary(section: CvSection): String` via plurals (`3 jobs`,
  `1 school`, …; contact/summary: the first field's value cut to 40 chars).
- Produces `@Composable fun FieldEditor(field: CvField, onSave: (FieldValue) -> Unit,
  onDismiss: () -> Unit)`: a dialog; text → one text box, lines → a text box with one
  line per entry, check → a switch, choice → radio buttons.

- [ ] **Step 1: Tests:** `allClosedAtFirst`, `tapOpensOneClosesOther`,
  `flagShowsOnClosedSection`, `redBeatsYellowOnClosedSection`,
  `linesEditorSplitsOnNewlines` (`"a\n\n b "` → `["a", "b"]`).
- [ ] **Step 2–4:** run → fail; implement; run the checks. **Commit:**
  `feat: CV sections that open one at a time`.

### Task 6 (app): Master CV screen

**Files:**
- Create: `ui/cv/MasterCvRoute.kt`, `ui/cv/MasterCvScreen.kt`, `ui/cv/MasterCvViewModel.kt`,
  `ui/cv/MasterCvUiState.kt`; tests `MasterCvScreenTest.kt`, `MasterCvViewModelTest.kt`
- Modify: `navigation/Keys.kt` (`MasterCvKey`, `openOnMe()`), `navigation/AppNav.kt`,
  `ui/me/MeScreen.kt` + `MeRoute.kt` (a "CV" group: "Master CV" with `me_line`-style
  sub, and "Photo"), `KeysTest.kt`

**Interfaces:**
- Consumes: `CvRepository`, `CvSections`, `FieldEditor`.
- Produces: `MasterCvKey`, `PhotoKey` (Task 7), and
  `fun MutableList<NavKey>.openOnMe(key: NavKey)`: the stack becomes `[Feed, Me, key]`
  (so back from any CV screen is Me).

- [ ] **Step 1: Tests:** `KeysTest.openOnMeStacksOverMe` (from `[Feed, Saved]` →
  `[Feed, Me, MasterCv]`; a second tap adds nothing); `MasterCvViewModelTest`:
  `loadsBothLanguages`, `pollsWhileOpen` (an open request → reloads every 5 s with the
  test clock; stops once none is open), `editSendsPathAndValue`, `serverErrorShows422Text`
  (the `detail` of a 422 on screen, the field editor stays open);
  `MasterCvScreenTest`: `languageTabsSwitchCv`, `approveOnlyForDraft`,
  `uploadButtonWhenNoCv`, `backCallsOnBack`.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Top bar "Master CV" with back. HU / EN tabs (only the
  languages that exist; a working request's message as a line above). `CvSections` with
  each item's fields as rows (label, value, ⚠ text); tap a field → `FieldEditor`; a
  "Remove" text button on removable items, with a confirm dialog. "Approve" at the
  bottom while `draft`. "Upload a new CV (PDF)" through
  `ActivityResultContracts.OpenDocument(arrayOf("application/pdf"))`; bytes read with
  `contentResolver`, base64'd, sent; nothing stored.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: the master CV in the app`.

### Task 7 (app): Photo with a crop step

**Files:**
- Create: `ui/cv/PhotoRoute.kt`, `ui/cv/PhotoScreen.kt`, `ui/cv/PhotoViewModel.kt`,
  `ui/cv/Crop.kt`; tests `CropTest.kt`, `PhotoViewModelTest.kt`, `PhotoScreenTest.kt`
- Modify: `gradle/libs.versions.toml`, `app/build.gradle.kts` (exifinterface)

**Interfaces:**
- Produces `fun cropRect(imageW: Int, imageH: Int, frame: Float, scale: Float,
  offset: Offset): Rect`: the part of the image (in image pixels) under the round frame
  of size `frame`, clamped so the frame never shows outside the image (scale ≥ the
  "cover" scale).
- Produces `fun encodePhoto(bitmap: Bitmap, rect: Rect): ByteArray`: a square JPEG,
  800 × 800 (smaller if the rect is smaller), quality stepped down from 90 until
  ≤ 1 000 000 bytes.
- Produces `fun uprightBitmap(bytes: ByteArray): Bitmap`: decoded, rotated by the EXIF
  orientation, at most 2048 px on the long side.

- [ ] **Step 1: Tests:** `CropTest`: `centredAtCoverScale` (4000×3000, no offset → the
  middle 3000×3000), `zoomTwiceHalvesRect`, `offsetClampsAtEdge`,
  `scaleNeverBelowCover`; `rotatesByExif` (a made-up 40×20 JPEG tagged
  `ORIENTATION_ROTATE_90` → 20×40, Robolectric); `staysUnderLimit` (a noisy
  3000×3000 bitmap → ≤ 1 000 000 bytes, starts with JPEG's `FF D8`);
  `PhotoViewModelTest`: `saveSendsBase64ThenReloads`, `removeClearsPhoto`,
  `tooBigFromServerShowsText` (413's `detail`); `PhotoScreenTest`: `removeOnlyWithPhoto`.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Screen: the current photo in a 160 dp circle (or the empty
  circle), "Choose photo" (`PickVisualMedia(ImageOnly)`) and "Remove". After choosing:
  the crop view fills the width, a round frame with a dimmed outside,
  `Modifier.transformable` for pinch and drag (no rotation), "Use photo" and "Cancel".
  "Use photo" → `cropRect` → `encodePhoto` → `setPhoto`; the bitmaps are dropped after.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: the CV photo with a crop step`.

### Task 8 (app): the Check CV screen

**Files:**
- Create: `ui/cv/CheckCvRoute.kt`, `ui/cv/CheckCvScreen.kt`, `ui/cv/CheckCvViewModel.kt`;
  tests `CheckCvScreenTest.kt`, `CheckCvViewModelTest.kt`
- Modify: `navigation/Keys.kt` (`CheckCvKey(val tailoredId: Long)`, opened over Saved:
  `[Feed, Saved, CheckCv]`), `navigation/AppNav.kt` (Saved's `onCheckCv`)

**Interfaces:**
- Consumes: `CvRepository.tailoredView/…`, `CvSections`, `FieldEditor`.
- Produces: `fun MutableList<NavKey>.openCheckCv(id: Long)` (`[Feed, Saved, CheckCv]`).

- [ ] **Step 1: Tests:** `KeysTest.openCheckCvStacksOverSaved`;
  `CheckCvViewModelTest`: `confirmSendsPath`, `pollsWhileOpen` (status `rendering` →
  reloads every 5 s until `approved`), `approveDisabledUntilCanApprove`;
  `CheckCvScreenTest`: `problemsListedAtTop`, `yellowMarkHasConfirm` (tap →
  `onConfirm(path)`), `redMarkHasNoConfirm`, `readOnlyWhenApproved` (no edit, no
  approve; "Open PDF" shown), `openAdCallsOnOpen`.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Top bar: the job's title, back. Above the sections: the
  problems (red box) and "other" marks. Each item: head, sub, fields (tap → editor while
  `draft`), its marks with their notes and, for 🟡 unconfirmed, "Confirm". Bottom bar:
  "Approve" (enabled by `canApprove`), "Open ad". When `approved`: "Open PDF", added in
  Task 10 (it opens the documents provider's URI with `ACTION_VIEW`, so the picker's
  delete-on-close rule covers it too).
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: check and approve a CV in the app`.

### Task 9 (app): the "CV ready" notification

**Files:**
- Create: `work/CvWatcher.kt` (the worker), `work/CvNews.kt`, `work/Notifier.kt`;
  tests `CvNewsTest.kt`
- Modify: `JobFinderApp.kt` (WorkManager's Hilt factory, the channel, the periodic
  job), `MainActivity.kt` (the permission ask; open the screen from the tap's extras),
  `AndroidManifest.xml` (`POST_NOTIFICATIONS`; remove WorkManager's default
  initializer), `data/SettingsRepository.kt` (`seenCv: Map<String, String>`,
  `askedNotifications: Boolean`), `libs.versions.toml`, `app/build.gradle.kts`

**Interfaces:**
- Produces `sealed interface CvNews { Ready(tailoredId, title), Failed(decisionId,
  title, text), MasterRead(language?), MasterFailed(text) }` and
  `fun cvNews(seen: Map<String, String>, saved: List<SavedJob>,
  master: MasterCvState): Pair<List<CvNews>, Map<String, String>>` (keys
  `"t:<decisionId>"` → stage, `"m:<requestId>"` → status; the new map is what is seen
  now).
- Produces `MainActivity` extras `open = "check_cv" | "master_cv"`, `tailored_id`.

- [ ] **Step 1: Tests** (`CvNewsTest`): `readyWhenMakingBecomesReady`,
  `failedWhenMakingBecomesFailed` (refused too: its text is the cap message),
  `saysEachChangeOnce` (the same input twice → news only the first time),
  `firstRunSaysNothing` (empty `seen` → no news, just the map),
  `renderingToApprovedSaysNothing`, `masterImportDone` (an open `cv_import` request
  now done → `MasterRead`).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** `CvWatcher` (`CoroutineWorker`, `@HiltWorker`): loads Saved
  and `cvView().state`, runs `cvNews`, posts one notification per news (tap → the
  activity with the extras), saves the map. Scheduled as unique periodic work (15 min,
  `NetworkType.CONNECTED`) and run once at app start. A network error: `Result.retry()`
  is not used (the next period comes anyway): `Result.success()`.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: a notification when a CV is ready`.

### Task 10 (app): Job Finder in the file picker

**Files:**
- Create: `files/CvDocumentsProvider.kt`, `files/PickerFiles.kt`;
  tests `PickerFilesTest.kt`, `CvDocumentsProviderTest.kt` (Robolectric)
- Modify: `AndroidManifest.xml` (the provider, authority
  `io.github.tardosakan.jobfinder.documents`, `android.permission.MANAGE_DOCUMENTS`,
  the `android.content.action.DOCUMENTS_PROVIDER` filter), `res/values/strings.xml`

**Interfaces:**
- Produces `data class PickerFile(val tailoredId: Long, val name: String)` and
  `fun pickerFiles(saved: List<SavedJob>): List<PickerFile>`: rows with
  `cv.stage == APPROVED`, `stage == OPEN`, and a `pdfName`, named
  `"<company> – <role>.pdf"` from `pdfName` without its `"CV - "` start.
- Produces the provider (one root "Job Finder", one flat folder; document id = the
  tailored id). `openDocument` downloads to `cacheDir/picker/<id>.pdf` and returns
  `ParcelFileDescriptor.open(file, MODE_READ_ONLY, handler) { file.delete() }`;
  `onCreate` and `MainActivity.onCreate` delete `cacheDir/picker/` (the shared
  `wipePickerCache(context)`). The repository is reached through a Hilt `@EntryPoint`.

- [ ] **Step 1: Tests:** `PickerFilesTest`: `onlyApprovedAndOpen`
  (applied, closed, draft → left out), `nameDropsCvPrefix`;
  `CvDocumentsProviderTest`: `listsPickerFiles` (fake repository → cursor rows with
  `application/pdf` and the names), `deletesFileOnClose`, `wipesLeftoversOnCreate`,
  `emptyWhenServerDown` (an `IOException` → an empty cursor, no crash).
- [ ] **Step 2: Run** → fail. **Step 3: Implement.** After Mark applied and after
  Approve, `notifyChange` on the root's children URI so an open picker refreshes.
- [ ] **Step 4: Run** the app checks. **Commit:** `feat: approved CVs in the file picker`.

### Task 11: docs, deploy, the phone check

**Files:**
- Modify: `docs/architecture.md` (the new routes, `cv/headline.py`), `docs/usage.md`
  (the app's CV screens, the picker), `docs/history.md`, `CLAUDE.md` ("Where we are"),
  the app's `README.md`/`CLAUDE.md` (WorkManager, the provider), this plan's Log.

- [ ] **Step 1: Deploy the server** to the Asus (`docs/plan-deploy-asus.md`; no schema
  change, so no backup step beyond the usual), record the rollback target.
- [ ] **Step 2: Phone check** (the author, with Claude): install the debug build; Me →
  Photo: a sideways photo, zoom and move, Use photo → upright in the circle; Me → Master
  CV: sections open one at a time, edit a field, back → Me; Saved: no score, the icon,
  Make CV → a notification within 15 min → tap → Check CV → confirm a 🟡, Approve; the
  new PDF's headline is the job's title; on a job site's upload, "Job Finder" in the
  picker lists "Company – Role.pdf", it uploads; Mark applied → gone from the picker;
  every back (arrow and gesture) slides the same way.
- [ ] **Step 3: Docs** as listed; commit and push both repos —
  `docs: the CV in the app (step 12)`.

## Log


Built 2026-10-28 in one run (Claude, inline), on `step-12-cv-app` in both repos. What
differed from the plan (the full ledger was kept while building):

- **Task 1:** as planned.
- **Task 2:** the GETs use `reading()` (query_only) like `/api/cv`; no extra query_only test.
- **Task 3:** the score stays in the models and DTOs; only the screens drop it.
  `signOf()`/`signed()` (the author's) are kept, unused for now; `ScoreText` went
  (`ScoreColor.kt` keeps the colours). The detail lost its "Match score…" label and total;
  reasons show a coloured dot; heading "Why it's here".
- **Task 4:** a check field is sent as "true"/"false" and an empty choice as "", as `cv.js`.
- **Task 7:** "can't open this picture" is a Kotlin constant, not a string resource.
  Versions added: exifinterface 1.4.2.
- **Task 9:** `CvSeenStore` holds what the watcher saw; the watcher is scheduled from
  `MainActivity` (not the Application, which Robolectric's tests run). A CV already ready
  for a job liked since the last look is news too. Versions: work 2.12.0, hilt-work 1.4.0.
- **Task 10:** the provider is tested through its functions (rows, copy, wipe, list);
  an open picker isn't told about changes (it asks the Asus each time it lists).
- **Final review** (a fresh reviewer, both repos): no critical findings. Fixed: the
  headline cut real titles at commas and left "(Java" open (`2d93440`); the watcher could
  queue several looks and ring twice (`13e1995`). Not a bug: mirrored selfies (EXIF 5/7)
  were already turned right; two tests now guard it. Deferred minors:
  - `openCopy` reuses `<id>.pdf`: two opens of one CV share the file (`createTempFile`);
  - `queryDocument` names only approved CVs of open jobs: "Open PDF" after the ad closed
    gets no name or size;
  - the picker's calls use OkHttp's 10 s timeouts and ignore `CancellationSignal`;
  - `SavedViewModel.makeCv`'s quiet reload is dropped while another load runs;
  - Check/Master CV polling stops after one failed poll; overlapping loads can apply an
    older answer last;
  - `PhotoViewModel`'s first load sets `saving = true`;
  - `CvWatcher` logs an IOException every 15 min while the Asus is out of reach.
