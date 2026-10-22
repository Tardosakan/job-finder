# Design pass: design system and phone mockups

Step 4 of the priority order in `docs/roadmap.md` §8. Approved on the phone on 2026-10-22.
These files are the source of two private Claude artifacts:

- **Design system**: <https://claude.ai/artifact/VNzBGWJ41hD2SUKa8k2szu>
- **Phone mockups** (a canvas of clickable prototypes):
  <https://claude.ai/artifact/WiNw8KMCZChhJYS693KRj8>

## `design-system/`

- `tokens.json`: colours for the dark (first) and light themes, type styles, spacing,
  radii, the drag shadow and sizes.
- `README.md`: the usage rules (wording, colour roles, type, layout, motion, icons).
- `components/bundle.css`: plain CSS classes (`jf-*`) over the tokens, with no framework. The
  restyle of `src/job_finder/web/static/app.css` can start from it.
- `components/<Name>/`: a preview and the guidelines for each of the 15 components.

## `mockups/`

The canvas: Material 3, dark by default, at Samsung Galaxy S22+ size (384 × 832 CSS px).

- `Main.dc.html`: the whole prototype in one file: Feed (Cards and List), job detail,
  Filters, Saved and the application steps, Me, the master CV, both onboarding paths, and the
  empty, offline and "run still going" states. Every other `After…`, `Filters…`, `Saved…`
  and similar board loads `Main` with a different starting screen.
- `Before*.dc.html` + `before.css`: the app as it was on 2026-10-22, rebuilt from `app.css`
  and the templates.
- `prototype.css`: the tokens as CSS variables per theme, and the pieces the design system
  doesn't have yet: checkbox, switch, removable chips, list items, progress, application
  steps, the CV paper.
- `ds/jobfinder/`: the copy of the design system the canvas loads.
- `canvas.json`: the board layout and the notes beside each row.

The `.dc.html` files use the artifact's own format (`<x-dc>`, `sc-if`/`sc-for`,
`{{holes}}`), so they render only in the canvas, not as plain HTML.

All job ads, companies and the CV ("Minta Anna") are invented.

## Before the restyle

- Add the components that exist only in `prototype.css` (checkbox, switch, removable chip,
  list item, progress, steps, CV paper) to the design system.
- Self-host Instrument Sans and a Material Symbols subset under `web/static/`, so the phone
  makes no outside requests.
- Keep every UI string in one catalogue, ready for a Hungarian version.
