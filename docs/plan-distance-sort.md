# Sort by distance: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** each job's straight-line distance from home in whole km on the card and the List
row (`Budaörs · 23 km`), and a "Distance" sort, nearest first, on the web and in the app.
Roadmap §8, item 9.

**Architecture:** a bundled table of Hungarian towns with coordinates (from GeoNames) and a
small web-safe module `job_finder/geo.py` that finds a town and measures km. `feed_now()`
reads home from the approved master CV's `Contact.place`, and each request stamps
`JobView.distance_km`. Nothing is stored and there is no migration. The card's place text,
the List meta line and `/api/feed` carry the figure, so the app shows it without new UI.
The app only gets the fifth sort chip.

**Tech Stack:** Python 3.12, FastAPI, Jinja (server); Kotlin, Jetpack Compose (app
`job-finder-android`, typed by the author in Android Studio).

**Spec:** `docs/superpowers/specs/2026-11-12-distance-sort-design.md` (approved
2026-11-12).

## Global Constraints

- Figure: the haversine distance, rounded to whole km, written `23 km` (no "≈"). The home
  town itself is `0 km`.
- No distance: remote jobs (`work_mode == "remote"`, even with a town), county-only places,
  a town not found or found in several counties with no county to choose, towns abroad,
  no approved master CV, or no home town in it. Hybrid and `unknown` work modes with a
  town do get one.
- Several towns: the nearest.
- Sort `"distance"`: nearest first; jobs without a distance go last, in rank order (what
  `sort_jobs` already does with a `None` key).
- Home: the **approved** master CV's `Contact.place`, HU first, then EN. Drafts don't count.
- No outside lookups at run time; the town table is a file in the package.
- `geo.py` is web-safe: it imports nothing from `enrich`, `pipeline`, `extract.ai`,
  `cv.ai`, `cv.pdf`, `cv.render`, `worker` (`test_web_never_imports_costly_modules`).
- Not in the ranking score, not a filter.
- GeoNames is CC BY 4.0: credit it in the README.

## Review Focus

1. **Home written with extras:** "2040 Budaörs", "Budapest, XI. kerület", "1117 Budapest",
   "Szentendre, Pest megye" → the right town (Task 2 test
   `test_home_town_reads_postcode_district_and_county`).
2. **Accents and case:** a job's "Szekesfehervar" or "SZÉKESFEHÉRVÁR" matches
   Székesfehérvár (Task 2 test `test_find_town_ignores_case_and_accents`).
3. **A shared town name, no county:** no distance rather than a guess (Task 2 test
   `test_shared_name_needs_the_county`).
4. **A home change shows at once:** approving a CV with a new town changes the next
   `/api/feed` (Task 4 test `test_new_home_changes_the_next_feed`).
5. **No home yet:** the distance sort still works (everything in rank order) and List says
   why no distances show (Task 4 test `test_distance_sort_without_home_says_why`).

---

### Task 1: The town table

**Files:**
- Create: `scripts/build_towns.py` (dev-only: downloads GeoNames `HU.zip` and
  `admin1CodesASCII.txt`, writes the table; not part of the package)
- Create: `src/job_finder/data/hu_towns.csv` (committed output)
- Modify: `README.md` (a "Data" credit line: GeoNames, CC BY 4.0, link)
- Test: `tests/test_geo.py`

**Interfaces:**
- Produces: `hu_towns.csv` with the header `name,county,lat,lon`. `county` is the county
  name without " megye", as `normalise_county()` gives it, with "Budapest" for the capital.
  `lat`/`lon` are decimals with 4 places.

- [ ] **Step 1: Write the failing test**

```python
def test_town_table_has_the_settlements():
    rows = list(csv.DictReader(TOWNS_CSV.open(encoding="utf-8")))
    assert 3000 <= len(rows) <= 4500
    by = {(r["name"], r["county"]) for r in rows}
    assert {("Budapest", "Budapest"), ("Budaörs", "Pest"),
            ("Debrecen", "Hajdú-Bihar")} <= by
```

`TOWNS_CSV = Path(job_finder.__file__).parent / "data" / "hu_towns.csv"`.

- [ ] **Step 2: Run it:** `uv run pytest tests/test_geo.py -v`. Expected: FAIL (no file).
- [ ] **Step 3: Write `scripts/build_towns.py` and run it** (`uv run python
  scripts/build_towns.py`). Keep feature codes `PPLC, PPLA, PPLA2, PPLA3, PPL` only (no
  `PPLX` town parts, so Budapest districts don't become towns). Map `admin1` to the
  county with `normalise_county()`. When one name occurs twice in one county, keep the row
  with the larger population. If the count falls outside the test's range, adjust the code
  set rather than the test, and note why in the script.
- [ ] **Step 4: Run it:** expected PASS. Check the file is under ~200 KB.
- [ ] **Step 5: Commit:** `feat(geo): Hungarian town table from GeoNames`.

### Task 2: `geo.py`: find a town, read home, measure km

**Files:**
- Create: `src/job_finder/geo.py`
- Test: `tests/test_geo.py`

**Interfaces:**
- Consumes: `hu_towns.csv` (Task 1), `normalise_county` (`extract/facts.py`; move it to a
  web-safe spot if importing `extract.facts` pulls in anything costly; check with the
  import test).
- Produces:
  - `@dataclass(frozen=True) class Town: name: str; county: str; lat: float; lon: float`
  - `def find_town(name: str, county: str | None = None) -> Town | None`. The match ignores
    case and accents. One match → it. Several → the one in `county`, else `None`.
  - `def home_town(text: str | None) -> Town | None`: reads the CV's free text.
  - `def km(a: Town, b: Town) -> int`: haversine on R = 6371 km, `round()`.
  - `def nearest_km(work_mode: str, kms: Sequence[int | None]) -> int | None`:
    **your function** (Task 3).
  - `def job_km(home: Town | None, places: Sequence[Place], work_mode: str) -> int | None`:
    with no home, `None`; else `nearest_km(work_mode, [km(home, t) if t else None for
    each place with a settlement])`.

- [ ] **Step 1: Write the failing tests**

```python
def test_find_town_ignores_case_and_accents():
    assert find_town("Szekesfehervar").name == "Székesfehérvár"
    assert find_town("SZÉKESFEHÉRVÁR").name == "Székesfehérvár"

def test_shared_name_needs_the_county():
    # Pick a name the table holds in 2+ counties; find it in the CSV when writing the test.
    assert find_town(SHARED) is None
    assert find_town(SHARED, SHARED_COUNTY).county == SHARED_COUNTY

def test_unknown_town_is_none():
    assert find_town("Wien") is None

def test_home_town_reads_postcode_district_and_county():
    assert home_town("2040 Budaörs").name == "Budaörs"
    assert home_town("Budapest, XI. kerület").name == "Budapest"
    assert home_town("1117 Budapest").name == "Budapest"
    assert home_town("Szentendre, Pest megye").name == "Szentendre"
    assert home_town(None) is None and home_town("") is None

def test_km_budapest_debrecen():
    assert km(find_town("Budapest"), find_town("Debrecen")) == pytest.approx(194, abs=3)
    assert km(find_town("Budaörs"), find_town("Budaörs")) == 0

def test_job_km_takes_the_nearest_settlement():
    home = find_town("Budapest")
    places = [Place(settlement="Debrecen", county="Hajdú-Bihar"),
              Place(settlement="Budaörs", county="Pest"), Place(settlement=None, county="Pest")]
    assert job_km(home, places, "hybrid") == km(home, find_town("Budaörs"))
    assert job_km(None, places, "onsite") is None
```

- [ ] **Step 2: Run them:** `uv run pytest tests/test_geo.py -v`. Expected: FAIL (no
  module).
- [ ] **Step 3: Implement** everything above except `nearest_km`. Leave it as
  `raise NotImplementedError` with its docstring. Load the table once
  (`functools.cache`) into a dict from the folded name to the list of towns. Fold names
  with `unicodedata.normalize("NFKD")`, then drop the combining marks and casefold.
  `home_town`: drop a leading 4-digit postcode, split on the first comma; the rest is a
  county when it isn't a district (`kerület`, Roman numerals), with " megye" stripped.
- [ ] **Step 4: Run them:** all pass except `test_job_km_takes_the_nearest_settlement`
  (it waits for Task 3).
- [ ] **Step 5: Commit:** `feat(geo): find a town, read home, measure km`.

### Task 3: `nearest_km()` (written by Claude at the author's request)

**Files:** `src/job_finder/geo.py`, `tests/test_geo.py`

The author writes the body. Claude writes the docstring and the tests first.

```python
def nearest_km(work_mode: str, kms: Sequence[int | None]) -> int | None:
    """The km a card shows: None for a remote job, else the smallest known figure;
    None when no place has one. kms: one per place, None where the town wasn't found."""
```

- [ ] **Step 1: Tests**

```python
@pytest.mark.parametrize("mode, kms, want", [
    ("onsite", [23], 23),
    ("hybrid", [40, 12, None], 12),
    ("unknown", [7], 7),
    ("remote", [5], None),
    ("onsite", [None, None], None),
    ("onsite", [], None),
    ("onsite", [0, 9], 0),       # 0 km is a real figure, not "missing"
])
def test_nearest_km(mode, kms, want):
    assert nearest_km(mode, kms) == want
```

- [ ] **Step 2: The author writes the body;** run `uv run pytest tests/test_geo.py -v`.
  Expected: all pass, including `test_job_km_takes_the_nearest_settlement`.
- [ ] **Step 3: Commit:** `feat(geo): nearest_km (written by the author)`.

### Task 4: Distance on the feed, the card, the row and the API

**Files:**
- Modify: `src/job_finder/rank/ranker.py` (`JobView`: `distance_km: int | None = None`,
  which the ranker never reads)
- Modify: `src/job_finder/web/app.py` (`feed_now`)
- Modify: `src/job_finder/web/display.py` (`card_info`, `SORTS`, `SORT_LABELS`,
  `_SORT_KEYS`, a `with_distances` helper)
- Modify: `src/job_finder/web/api.py` (`Sort`, `FeedRowOut.distance_km`)
- Modify: `src/job_finder/web/strings/en.toml` (`list.sort.distance = "Distance"`,
  `list.no_home = "No distances: add your town to your CV (Me → CV)."`, and
  `place.km = "{km} km"`)
- Modify: `src/job_finder/web/templates/feed.html` (the `no_home` line above List when
  `sort == "distance"` and no home)
- Test: `tests/test_display.py`, `tests/test_api.py`, `tests/test_web.py`

**Interfaces:**
- Consumes: `home_town`, `job_km`, `Town` (Task 2); `approved_cv` (`db/cv.py`).
- Produces:
  - `def home_of(conn, profile_id: int) -> Town | None` (in `geo.py` is fine only if it
    stays web-safe; otherwise put it in `web/app.py`): approved HU, then EN →
    `home_town(cv.contact.place)`.
  - `def with_distances(jobs: Sequence[FeedJob], home: Town | None) -> list[FeedJob]`
    (`display.py`): `job._replace(view=dataclasses.replace(view, distance_km=...))`.
  - `feed_now()` returns the result with `visible` and `hidden` stamped, and the home
    (`tuple[FeedResult, list[Preference], Town | None]`), so the page can say "no home".
  - `SORTS = ("score", "salary", "newest", "experience", "distance")`; `Sort` matches.
  - `CardInfo.place`: `"Budaörs · 23 km"` when there is a distance (the facts and
    `RowInfo.meta` pick it up from there).
  - `FeedRowOut.distance_km: int | None`.

- [ ] **Step 1: Write the failing tests**

```python
# test_display.py
def test_card_place_shows_the_km():
    job = feed_job(places=[("Budaörs", "Pest")], work_mode="hybrid", distance_km=23)
    assert card_info(job).place == "Budaörs · 23 km"
    assert "Budaörs · 23 km" in row_info(job, None, []).meta

def test_card_place_without_km_is_unchanged():
    job = feed_job(places=[("Budaörs", "Pest")], distance_km=None)
    assert card_info(job).place == "Budaörs"

def test_distance_sort_nearest_first_missing_last():
    a, b, c = (feed_job(distance_km=k) for k in (40, None, 5))
    assert sort_jobs([a, b, c], "distance") == [c, a, b]

# test_api.py
def test_feed_row_carries_distance_km(...): ...  # distance_km == 23, meta has "23 km"

# test_web.py (client with an account and an approved CV, contact.place = "Budapest")
def test_new_home_changes_the_next_feed(client, ...):
    # a job in Debrecen: ~194 km; approve a CV with place "Debrecen": 0 km
def test_distance_sort_without_home_says_why(client, ...):
    # no CV: GET /?view=list&sort=distance shows t("list.no_home"), rows in rank order
def test_remote_job_shows_no_km(client, ...):
    # work_mode remote, settlement Budapest, home Budapest: no "km" on the row
```

Use the existing factories in `tests/factories.py`. Add a `distance_km` keyword where the
helper builds a `JobView`.

- [ ] **Step 2: Run them:** `uv run pytest tests/test_display.py tests/test_api.py
  tests/test_web.py -v -k "km or distance or home"`. Expected: FAIL.
- [ ] **Step 3: Implement** the interfaces above. `_SORT_KEYS["distance"] = lambda job:
  job.view.distance_km`. Both `feed` and `api_feed` use `feed_now`, so they stay the same.
  Check that `test_api.py:52` (`get_args(Sort) == SORTS`) still passes.
- [ ] **Step 4: Run the five checks** (CLAUDE.md). Expected: all clean, including
  `test_web_never_imports_costly_modules`.
- [ ] **Step 5: Commit:** `feat(web): distance on cards and List, sort by distance`.

### Task 5: The app's Distance chip (the author, Android Studio)

**Files (app repo `job-finder-android`):** `ui/feed/FeedSort.kt`,
`res/values/strings.xml`, the FeedSort test.

The km already reaches the app inside `meta` and the place fact, so nothing else changes.

- [ ] **Step 1: Test:** List shows five chips; `setSort(DISTANCE)` asks the fake API for
  `"distance"`.
- [ ] **Step 2: Implement:** `DISTANCE("distance")` last in `enum class FeedSort`, and the
  label `"Distance"`.
- [ ] **Step 3:** run the app's tests, then commit in the app repo:
  `feat: Distance sort chip`.

### Task 6: Docs, deploy, phone check

- [ ] **Step 1:** `docs/architecture.md`: `geo.py` and `data/hu_towns.csv`; roadmap §8
  item 9: sort by distance done. Commit `docs: distance sort`.
- [ ] **Step 2: Deploy** to the Asus as in `docs/plan-deploy-asus.md` (pull, restart
  `web`; no migration). Rollback target: the commit before Task 1.
- [ ] **Step 3: Phone check:** List → Distance: near jobs first, remote ones at the bottom
  with no km. Then put the CV's town in the approved CV if it isn't there yet.

## Log

- 2026-11-12: built and deployed; checked on the phone. Town names from KSH (GeoNames
  alone mixed in farmsteads), coordinates from GeoNames.
- After the phone check: the km moved to a round circle in front of every List row,
  coloured by distance (`display.distance_band`: near < 20 km, mid ≤ 60, far; remote a
  house); on the web it replaces the score; `/api/feed` sends `distance_band`.
- Deferred minors from the final review: a multi-town job shows "Budapest, Debrecen"
  with the nearest one's km; `home_of` doesn't try the EN CV when the HU CV's town isn't
  found; `geo.py`'s district pattern duplicates `extract/facts.py:182` (broader on
  purpose); informal county names ("Szolnok megye") don't match on clashing names.
