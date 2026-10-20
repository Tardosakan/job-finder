# Phase 8a, step 1: source adapters — Implementation Plan

Date: 2026-10-20 · Spec: `docs/roadmap.md` §4.1, §6 (rows "Source wiring", "Adapter interface"), §8 (8a.1).

**Goal:** the profession.hu collector becomes one adapter behind a source-agnostic
interface, found through a registry, switched on in a git-ignored `sources.toml`, with
its terms status declared in code. **No behaviour change:** every existing test passes
unchanged, and with profession on, a collect run stores the same postings as before.

**Architecture:** `sources/base.py` gains `Terms` and a `Collector` protocol
(`collect(searches) → Iterator[SearchOutcome]`). The keyword loop and its block/crash
handling move out of `pipeline._search` into `sources/keyword.py:search_each()`, which
any search-shaped source (profession today, aggregators later) uses. `sources/registry.py`
finds adapters by scanning the `job_finder.sources` package for a module-level `ADAPTER`,
so deleting `profession.py` + `profession_ad.py` leaves a working app. `cli` knows only the
registry.

**Tech:** Python 3.12 stdlib (`tomllib`, `pkgutil`, `importlib`), no new dependency.

## Global constraints

- Existing tests are **not edited**. New tests go in new files or are appended.
- No new migration (it would break `test_db.py`'s `LATEST_VERSION == 4`). The run-log
  record of adapters and terms status is **deferred to step 2** (see "Not in this step").
- `sources.toml` is git-ignored; `sources.example.toml` ships at the repo root.
- profession.hu's terms status, verbatim: `"forbidden by ÁSZF VI.1"`, forbidden = True,
  URL `https://www.profession.hu/hu/ff/contract/10113`.
- A forbidden adapter is **off unless its table says `enabled = true`**. A missing file
  turns every adapter off.
- Nothing outside `sources/profession*.py` imports those modules (a test enforces it).
- Don't deploy. The Asus needs a `sources.toml` before it pulls this (deploy note below).

## Decisions (mine, to check)

1. **Saved searches stay in the DB**, per profile (roadmap §6 "Keep"), not in
   `sources.toml`. §4.1 lists "profession.hu: its saved searches" as the adapter's
   settings. Moving them would change behaviour and fight phase 9's per-profile searches.
   The `[sources.profession]` table holds only `enabled` for now.
2. **TOML table name = the DB source name** (`profession`), the key already in
   `postings.source` and `saved_searches.source`. The display name `profession.hu` lives on
   the adapter.
3. **A refusal travels on the outcome:** `SearchOutcome.blocked: int | None = None` (a new
   field with a default, so the existing constructors still work). The pipeline builds its
   `blocked` dict from that instead of catching `SourceBlocked` itself.
4. **A forbidden adapter that runs is logged, not alerted.** One line on stdout and a
   `log.warning`. It is not a `Problem`, because that would make every morning a "warning"
   run with a Discord alert.
5. **Searches of a source that is off are left out of the plan silently.** If *every*
   saved search belongs to a source that is off, the run fails with a message that names
   `sources.toml` (not "No saved searches"). That rule is the user's piece (Task 3).

## Review focus

1. `sources.toml` is missing on the Asus after a pull → the 07:00 run must **fail loudly**
   with a message naming the file, not look like a quiet morning (Task 3 test).
2. A typo in `sources.toml` (`[sources.profesion]`, `enabled = "yes"`) → exit 2 with the
   bad key named, before any request (Task 2 tests).
3. A collector that raises mid-run (a future IMAP adapter losing its connection) → the
   other adapters still run, and the run shows the crash (Task 1 test).
4. Keyword order and dedup across keywords unchanged → same `run_searches` rows and
   postings (Task 3 equivalence test).
5. `enrich` with profession off → no ad page fetched (Task 3 test).

---

### Task 0: Slice 6 complete (docs only)

- [x] `docs/plan-phase-7.md`: tick D8, status line "D1–D8 done (D8: 2026-10-20)".
- [x] `docs/plan-deploy-asus.md` "Where we are" and `CLAUDE.md` "Where we are": the first
  real morning is done; phase 7 is closed. The card redesign is still not deployed.
- [x] Commit `docs: slice 6 done, first real morning on the Asus`.

### Task 1: `Collector` interface, `search_each`, pipeline over collectors

**Files:** modify `sources/base.py`, `pipeline.py`, `sources/profession.py`; create
`sources/keyword.py`; test `tests/test_adapters.py` (new).

**Interfaces (produces):**
- `base.Terms(status: str, forbidden: bool, url: str | None = None)` (frozen dataclass).
- `base.SearchOutcome.blocked: int | None = None` (last field).
- `base.Collector` (runtime-checkable Protocol): `name: str`;
  `collect(self, searches: Sequence[tuple[str, int]]) -> Iterator[SearchOutcome]`
  (`(keyword, max_pages)` pairs, in the order given).
- `keyword.search_each(source: Source, searches) -> Iterator[SearchOutcome]`: today's
  `pipeline._search` per keyword. Once one search is refused, the rest yield
  `SKIPPED_BLOCKED` (the constant moves here; `pipeline` re-exports it).
- `pipeline.run_collect(conn, sources: Mapping[str, Collector | Source], *, now, off: Collection[str] = ())`.
  A source without `collect` is driven by `search_each`. Plan rows are grouped by source
  in plan order, so the call order is unchanged. Rows whose source is in `off` are left out
  (Task 3 uses the count). A collector that raises: one outcome
  `(name, "*", 0, [], 0, error="crashed: <Type>: <msg>")`, then the next source.
- `ProfessionSource.collect(searches)` = `yield from search_each(self, searches)`.

- [x] Tests first, then run them red:
  - `test_search_each_skips_after_block`: fake raises `SourceBlocked(…, 403)` on "a" →
    outcomes for a, b: `blocked == 403`, then `SKIPPED_BLOCKED`; "b" never searched.
  - `test_collector_is_used_when_present`: a fake with `collect` gets all its searches in one call.
  - `test_crashing_collector_does_not_stop_other_sources`: two sources, the first's
    `collect` raises → the second's cards are stored, status "warning" or worse, outcome
    error starts with `"crashed: "`.
  - `test_searches_of_an_off_source_are_left_out`: `off={"profession"}` → fake not called,
    no `run_searches` rows.
  - `test_profession_source_is_a_collector`: `isinstance(ProfessionSource(fetcher), Collector)`.
- [x] Implement; all tests (old + new) green; the five checks clean.
- [x] Commit `refactor(sources): collector interface; keyword loop leaves the pipeline`.

### Task 2: Registry, terms, `sources.toml`

**Files:** create `sources/registry.py`, `sources.example.toml`; modify
`sources/profession.py`, `.gitignore`; test `tests/test_registry.py` (new).

**Interfaces (produces):**
- `registry.AdapterSpec(name: str, display_name: str, terms: Terms, build: Callable[[PoliteFetcher, Mapping[str, Any]], Collector])`.
- `registry.available(package: str = "job_finder.sources") -> dict[str, AdapterSpec]`:
  `pkgutil.iter_modules` over the package, imports each module, collects its `ADAPTER`.
  Duplicate names → `ValueError`.
- `registry.SourceConfigError(ValueError)`.
- `registry.load_source_config(path: Path, specs: Mapping[str, AdapterSpec]) -> dict[str, dict[str, Any]]`:
  enabled adapter name → its settings (the table without `enabled`). Missing file → `{}`.
  Errors: invalid TOML, a top-level key other than `sources`, an unknown adapter name, a
  non-bool `enabled`, any other key in profession's table (it takes none yet; each spec
  will declare its keys when an adapter has some: for now `AdapterSpec.settings: frozenset[str] = frozenset()`).
  `enabled` defaults to `not spec.terms.forbidden`.
- `profession.TERMS`, `profession.ADAPTER` (build → `ProfessionSource(fetcher)`).

- [x] Tests first: `test_profession_is_registered_as_forbidden`,
  `test_available_finds_adapters_in_a_package` (a temp package with one module holding
  `ADAPTER`), `test_missing_file_enables_nothing`, `test_forbidden_adapter_off_without_enabled_true`,
  `test_enabled_true_turns_it_on`, `test_unknown_adapter_is_an_error` (message names it),
  `test_enabled_must_be_a_bool`, `test_unknown_setting_is_an_error`, `test_bad_toml_is_an_error`,
  `test_example_file_parses` (loads `sources.example.toml`: profession off),
  `test_only_profession_modules_import_profession` (AST scan of `src/job_finder/**.py`).
- [x] Implement; green; checks clean.
- [x] Commit `feat(sources): adapter registry, terms status, sources.toml`.

### Task 3: CLI wiring, the "nothing on" rule, equivalence

**Files:** modify `config.py` (`Settings.sources_path: Path = Path("sources.toml")`, env
`JOB_FINDER_SOURCES`), `cli.py` (`_default_sources` via registry, `UsageError` on
`SourceConfigError`, forbidden notice, `off` passed to `run_collect`), `health.py`;
test `tests/test_sources_cli.py` (new).

- `health.off_sources_problem(off_with_searches: Mapping[str, int], planned: int) -> Problem | None`:
  **the user's piece** (below). `run_collect` adds it to the problems (it gets the count of
  left-out searches per source from Task 1's `off` filtering).
- Forbidden notice, stdout and `log.warning`, once per run per adapter:
  `"profession.hu is on in sources.toml; its terms status: forbidden by ÁSZF VI.1"`.

- [x] Tests first: `test_collect_without_sources_toml_fails_naming_the_file` (registry path,
  saved searches exist, no file → exit 1, output contains `sources.toml`, nothing fetched),
  `test_bad_sources_toml_exits_2`, `test_forbidden_adapter_notice_printed`,
  `test_enrich_fetches_no_ad_pages_when_profession_off`,
  `test_registry_path_stores_same_postings_as_direct_source`: two temp DBs, same saved
  searches, an `httpx.MockTransport` serving `tests/fixtures/profession/` pages (no sleep:
  monkeypatch `time.sleep`). One run injects `ProfessionSource` directly (the old wiring),
  the other goes through `sources.toml` + registry. `postings` rows (minus timestamps and
  ids) and `run_searches` rows are equal.
- [x] Implement; green; checks clean.
- [x] Commit `feat(cli): sources come from the registry and sources.toml`.

### Task 4: Docs

- [x] `CLAUDE.md` architecture (`sources/` registry, keyword, terms, `sources.toml`),
  `docs/roadmap.md` §8 8a.1 status, this plan's checkboxes.
- [x] Deploy note added to `docs/plan-deploy-asus.md` "Updating later" (not run now):
  **before** `git pull` on the Asus, `cp sources.example.toml sources.toml` and set
  `enabled = true` under `[sources.profession]`; after the pull, check one `collect` by hand
  outside 06:25–07:40 and compare `runs` with the day before.
- [x] Summary to the user, then commit `docs: phase 8a step 1 (source adapters)`.

## Built (2026-10-20)

All tasks done test-first; 502 tests pass, the existing tests unedited. `off_sources_problem()`
was written by the user: quiet when other sources ran, "failed" when searches exist and
none ran. Deviations from the plan: the forbidden-notice test does not check the exit code
(the `search_page.html` fixture has deliberately broken cards, so that run fails), and the
equivalence test compares the requested URLs too.

## Deploy on the Asus (done 2026-10-20)

Outside 06:25–07:40. Create `sources.toml` **before** pulling, so no timer run can see the
new code without it.

```
$ cd /srv/job-finder
$ cat > sources.toml <<'TOML'
[sources.profession]
# Terms status "forbidden by ÁSZF VI.1"; on by the author's choice (docs/roadmap.md §4.1).
enabled = true
TOML
$ chmod 600 sources.toml
$ git pull && uv sync --frozen && uv run pytest -q | tail -1
$ git status --short                  # expect nothing: sources.toml is git-ignored
$ uv run job-finder search list | tail -n +2 | wc -l      # the saved searches (12)
```

No migration (schema stays 4) and no unit file changed. The pull also brings the card
redesign (`docs/plan-phase-7-cards.md`, not deployed yet), and the venv runs the code on
disk, so the web app would pick it up at its next restart anyway: restart it now and do
that plan's open tap/drag check on the phone
(`sudo systemctl restart job-finder-web && systemctl is-active job-finder-web`). The next 07:00 run is the check:
`uv run job-finder runs --limit 2` shows the new run beside yesterday's, with its
"new / seen" numbers in the usual range, and the journal shows the terms notice:
`journalctl -u job-finder.service --since today | grep "terms status"`.
Rollback: `git checkout <previous commit> && uv sync --frozen` (`sources.toml` can stay).

**Done:** deployed 2026-10-20; runs #10 and #11 ok, the terms line is in the journal.

## Not in this step

- The run-log record per adapter with its terms status (a migration, schema 5, and
  `test_db.py`'s version pin updated with it): step 2, together with the IMAP adapter.
- Per-adapter health checks, the source's display name on the card link, IMAP.
