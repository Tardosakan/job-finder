# Design pass: design system and phone mockups

Step 4 of the priority order in `docs/roadmap.md` §8. Approved on the phone on 2026-10-22,
with one change: no hidden-jobs view (below). Next: a plan for the restyle.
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
- `components/<Name>/`: a preview and the guidelines for each of the 23 components.

## `mockups/`

The canvas: Material 3, dark by default, at Samsung Galaxy S22+ size (384 × 832 CSS px).

- `Main.dc.html`: the whole prototype in one file: Feed (Cards and List), job detail,
  Filters with each hide rule's count, Saved and the application steps, Me, the master CV,
  both onboarding paths, and the empty, offline and "run still going" states. Every other `After…`, `Filters…`, `Saved…`
  and similar board loads `Main` with a different starting screen.
- `Before*.dc.html` + `before.css`: the app as it was on 2026-10-22, rebuilt from `app.css`
  and the templates.
- `prototype.css`: the tokens as CSS variables per theme, the screen layout (`app-*`), and
  its own copies of the pieces since added to the design system (checkbox, switch, removable
  chips, list items, progress, application steps, the CV paper).
- `ds/jobfinder/`: the copy of the design system the canvas loads.
- `canvas.json`: the board layout and the notes beside each row.

The `.dc.html` files use the artifact's own format (`<x-dc>`, `sc-if`/`sc-for`,
`{{holes}}`), so they render only in the canvas, not as plain HTML.

All job ads, companies and the CV ("Minta Anna") are invented.

## No tab bar (decided 2026-10-23, after R4)

The bottom navigation bar is gone: the decision bar (Not for me · Undo · Interested) owns the
bottom of the screen. The Feed is home; its top bar has Saved (`bookmark`), Filters (`tune`)
and Me, a round `person` button at the top right on every page. Saved, Filters and Me have
a back arrow to the Feed. A run with problems no longer shows as a banner over the cards:
the Me button gets a dot (orange for a warning, red for an error) and the banner is at the
top of Me. The quiet "run went fine" line and "still going" stay on the Feed. The canvas
still shows the approved tab bar.

## List sorts and compares (decided 2026-10-23, before R5)

The **Cards | List** switch sits on its own row under the Feed's top bar (the bar is full).
List is for comparing the jobs Cards shows one by one: sort chips (Score · Salary · Newest ·
Less experience), a salary box with the range and middle of the list, and on each row a
salary bar (where its pay sits in that range) and small tags (experience, languages, age).
No quick filters: the profile filters, List only sorts. Comparing two jobs side by side
waits for the application tracker. Details: `docs/plan-restyle.md`, decision 7. The
canvas still shows the plain List.

## No hidden-jobs view (decided 2026-10-22)

The app has no Hidden tab and no Hidden filter. Jobs a rule hides never show on the phone.
Instead, the Filters screen shows how many jobs are hidden right now. A line at the top
gives the total. Each hide rule says how many jobs it hides ("Hides 23 jobs"); a rule that
is switched off says how many it would hide. A rule that hides too much stands out without
a list to scroll. To see the hidden jobs themselves, use `job-finder ranked --hidden` on the
Asus. It stays as it is.

The old Hidden tab is kept on the canvas only as a "before" board.

## Before the restyle

- ~~Add the components that exist only in `prototype.css` to the design system.~~ Done 2026-10-22:
  `HideCount`, `Checkbox`, `Toggle` (the on/off switch; `jf-switch` is the view switch),
  `InputChip`, `ListItem`, `Progress`, `Steps`, `CvPaper`, plus the `paper-*` colour tokens.
  The canvas keeps its `app-*` copies, so the approved mockups don't change.
- Self-host Instrument Sans and a Material Symbols subset under `web/static/`, so the phone
  makes no outside requests.
- Keep every UI string in one catalogue, ready for a Hungarian version.
