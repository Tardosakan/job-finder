# NavBar

The Material 3 navigation bar with three destinations: **Feed**, **Saved** and **Me**.

**You provide:** three links, `aria-current="page"` on the current one.

- Feed holds Cards and List (with the Hidden filter). Saved holds Interested jobs and later applications. Me holds your CV, filters and settings.
- The current tab gets the filled icon on a `primary-container` pill, and its label turns from `ink-muted` to `ink`.
- Fixed to the bottom with `padding-bottom: calc(var(--space-4) + env(safe-area-inset-bottom))`. Hidden in the detail view and while typing in a form.
