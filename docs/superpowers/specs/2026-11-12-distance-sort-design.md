# Sort by distance: design

Roadmap §8, priority item 9 (the author's phone list, 2026-10-29). Agreed in chat on
2026-11-12.

## Why

When the author scrolls the feed, they want to know at a glance how far each job is from
home, and to see the near ones first. Straight-line km between towns is enough; road
distance and travel time are not wanted.

## What the author decided

- **The figure:** the straight-line distance in whole km, from the home town to the job's
  town, shown as plain `23 km` (no "≈", no decimals).
- **Home** is the town in the master CV's contact block (`Contact.place`,
  `cv/model.py`). No new setting. No master CV, or no town in it → no distances anywhere,
  and the distance sort behaves like an empty key (see below).
- **Remote jobs:** no distance shown, even when the ad names a town (`work_mode ==
  "remote"`).
- **Hybrid jobs:** the distance shows, as for on-site (the author, 2026-11-12: you still
  travel there). `unknown` work mode with a town also shows it.
- **Several towns in one ad:** show and sort by the nearest one.
- **Only a county, or a town that can't be found:** no distance shown.
- **The sort:** a new "Distance" sort, nearest first. Jobs without a distance (remote,
  county only, unknown town, abroad, no home) go to the bottom of it.
- **Both the web list and the Android app** get the figure and the sort.

## Goals

- A distance on the card wherever a place already shows (the web card and List row, the
  app's Feed row/card via `/api/feed`).
- "Distance" as a fifth sort beside score, salary, newest and experience (`display.SORTS`,
  and the app's sort chips), with the same "missing goes last" rule the other sorts use.

## Non-goals

- Road distance, travel time, public transport, a maps API.
- Distance in the ranking score or as a filter ("only within 50 km"). Possible later; not
  asked for now. *(My call: the roadmap item says "sort", and the author asked only for
  the figure and the sort.)*
- Towns abroad: they get no distance in this version.
- A separate home setting in the app or the profile TOML.

## Anti-goals

- Any outside lookup at run time (geocoding web services): it would send places out of
  the Asus and break the polite-fetching spirit. Coordinates come from a file in the repo.
- A wrong distance is worse than none: a town that matches several places, or doesn't
  match at all, shows nothing rather than a guess.

## Constraints

- The web app must not import `enrich`, `pipeline`, `extract.ai`, `cv.ai`, `cv.pdf`,
  `cv.render` or `worker` (tests enforce it). The distance code must be a small, web-safe
  module.
- GETs open the DB `query_only`: the distance is computed when the page or the API
  response is built, not stored. *(My call: it needs no migration, and changing the home
  town takes effect at once.)*
- Job places come from `facts.places` (`Place.settlement`, `Place.county`), which the
  ad parsers and the AI read already fill. Budapest districts are already reduced to
  "Budapest".
- Field-neutral: nothing here is tech-specific.

## Left to the builder

- **The town list:** a bundled, open-licence table of Hungarian settlements with
  coordinates (e.g. GeoNames' HU extract, CC BY 4.0, cut down to name + county + lat/lon,
  credited in the README). Small enough to load once per process.
- **Matching a town:** case- and accent-tolerant on the name; when a name exists in
  several counties, the job's county picks the right one; still ambiguous → no distance.
  The home town is matched the same way.
- **The formula:** the haversine (great-circle) distance, rounded to whole km. A job in
  the home town shows `0 km`.
- **Which CV language** gives the home town (the HU and EN master CVs hold the same
  contact block; take whichever exists, HU first).

## Settled after the builder check (my calls)

- **Which master CV:** the approved one only. A draft's town change takes effect when
  the draft is approved, like every other CV change.
- **Reading the home string:** `Contact.place` is free text, so the builder strips a
  postcode ("2040 Budaörs"), a district ("Budapest, XI. kerület" → Budapest) and reads an
  optional county after a comma ("Szentendre, Pest megye"). A town name shared by
  several counties with no county given → no distances; the fix is to write the county
  in the CV's town field. The settings or the List page may say why no distances show
  (builder's call on the wording).
- Where the figure sits on the card and the row (next to the town in the meta line is the
  obvious spot), its catalogue key in HU and EN, and the sort chip's label
  ("Távolság" / "Distance").
- The API field: e.g. `distance_km: int | None` on `FeedRowOut`; the Android app shows it
  and adds the chip (the Kotlin side is the author's to type in Android Studio, as in the
  earlier steps).
