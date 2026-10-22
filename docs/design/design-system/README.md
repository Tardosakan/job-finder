Job Finder is a private phone app (a PWA on a Samsung Galaxy S22+) that shows one person the jobs a daily run collected, ranked by their own preferences. It is built on Material 3, so it feels native on Android, and it aims to stay calm: quiet dark surfaces, one blue accent, and numbers that are easy to read at a glance. Design dark first; the light theme gets the same care.

## Principles

- **Nothing covers the text.** Scores, buttons and banners all sit in the page's flow or in bars that are part of the layout. Nothing is absolutely positioned over content.
- **Cards and List are separate screens.** Cards shows one job and you swipe it; List shows all jobs and you scroll and tap. Never mix the two.
- **Numbers are the loudest thing.** The score and the salary use the number styles (`score-*`, `salary`); everything around them stays quiet.
- **No hidden-jobs view.** Jobs a rule hides never show in the app. The Filters screen says, next to each hide rule, how many jobs it hides right now ("hides 23 jobs"), so a rule that hides too much stands out. To see the hidden jobs themselves, use `job-finder ranked --hidden` on the Asus.
- **One accent.** `primary` means "yes, this one": Interested, a positive score, the selected tab, links, focus. Don't use it for decoration.

## Content

- English first, Hungarian later. **Every user-facing string lives in one catalogue** (for example `web/strings/en.toml`, keyed like `feed.empty.title`), never in templates or JS. Plan for Hungarian strings being up to 30% longer: buttons in the decision bar wrap their label rather than truncate.
- Sentence case everywhere: "Not for me", "Check filters", "Open on profession.hu". No all-caps labels.
- Talk to the person as "you"; the app doesn't say "I" or "we".
- Decision words are fixed: **Interested** and **Not for me** (buttons, drag intent, toasts: "Saved as Interested"). The tabs are **Feed**, **Saved** and **Me**. In Feed, the views are **Cards** and **List**.
- Numbers: scores always signed with a real minus (`+7`, `0`, `−4`). Money in full with a no-break space every three digits and `Ft` after: `650 000 Ft`. One figure when the minimum equals the maximum. Say "gross" or "net" in words, never *Br.* or *Nettó*.
- Times: relative for ads ("2 days ago", "Today"), absolute for runs ("Today 07:00", "Tue 21 Oct 07:00"), 24-hour clock.
- Errors and empty screens say what happened and what to do next, naming the file or button. No apologies, no jokes.
- Job ads in Hungarian are shown as written; only the app's own words are translated.

## Color

- Page: `surface`. Cards, the List group and form entries: `surface-card`. Bottom bars: `surface-bar` with a `hairline` border on top. Fact tags, the card behind the top card and neutral banners: `surface-high`.
- Text: `ink` for main text and numbers, `ink-muted` for everything secondary. Both pass 4.5:1 on all four surfaces in both themes.
- `primary` for positive scores, Interested and links; text on it is `on-primary`. Selected states (tab pill, pressed chip, chosen view) use `primary-container` with `on-primary-container`.
- `pass` for negative scores and hide reasons; the Not for me button uses `pass-container` with `on-pass-container`. Passing is a normal choice, so it is orange, never `error` red. Blue against orange also stays distinct for red–green colour blindness, and every score carries its sign as well.
- `warning-container` and `error-container` only for run problems and form errors; `error` for a field's border and message.
- Borders of controls use `outline` (3:1 on every surface). `hairline` is for dividers only.
- Focus: a 2px solid `focus` ring with a 2px gap, on everything you can tab to.
- Shadows: only `shadow-drag`, on a card while it is dragged. Elsewhere, depth comes from the surface tones.

## Type

- One family, **Instrument Sans** (Google Fonts, variable weight and width), with the system sans as fallback. In the app, self-host its woff2 files under `web/static/` so the phone makes no outside requests.
- Numbers: `score-lg`, `score-md`, `score-sm` and `salary` set tabular figures and `font-stretch: 87.5%`. Use them for every score and amount, including the weights in "Why this score".
- Text: `title-lg` for top bars and the detail title, `title-md` for the card title, `title-sm` for list rows and section headings, `body` for running text, `body-sm` for company and place, `label` for buttons, `label-sm` for tab labels and field labels.
- Titles wrap (`text-wrap: balance`) and never truncate.

## Spacing, shape, layout

- 4px base: `space-1` 4 through `space-7` 48. Screen gutter `space-4`, card padding `space-5`.
- Shapes by role: `radius-lg` for the swipe card only, `radius-md` for banners and the List group, `radius-sm` for tags, chips and fields, `radius-full` for buttons and pills.
- Touch targets are at least `size-touch` (48px). Top bar `size-topbar`, navigation bar `size-nav` plus the bottom safe-area inset.
- Screen frame, top to bottom: top app bar, run status, content, then (in Cards and the detail view) the decision bar, then the navigation bar. The content area ends where the bars begin.

## Motion

- Swipe: the card follows the finger with a 2–3° tilt and `shadow-drag`; the head row shows the intent. Past 30% of the card width a release decides and the card leaves in 200 ms; otherwise it springs back.
- Detail view: slides up in 200 ms, closes with back or Escape.
- With `prefers-reduced-motion`, no tilt, slide or fly-out: fade instead.

## Iconography

- **Material Symbols Rounded**, weight 400, 24px (20 in buttons, 18 in tags and chips). Outline by default; filled for the selected tab and for Interested's heart.
- Icons in use: `work` Feed, `bookmark` Saved, `person` Me, `style` Cards, `view_list` List, `favorite` Interested, `close` Not for me, `undo`, `arrow_back`, `open_in_new` (links that leave the app), `location_on` place, `home_work` work mode, `schedule` hours and run in progress, `public` remote region, `visibility_off` a hide rule's count on Filters, `tune` Filters, `check_circle`, `check`, `warning`, `error`, `expand_more`, `add`, `delete`, `edit`, `chevron_right`, `dark_mode` and `light_mode` (theme on Me), `description` (CV), `upload_file`.
- In the app, ship these as a subset font or inline SVG under `web/static/`, not from Google's servers. No emoji and no text glyphs (✕, ♥, ↶) as icons.
- There is no logo. The app name is set in plain type.
