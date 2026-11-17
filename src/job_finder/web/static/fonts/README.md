# Fonts

Served from here so the phone makes no outside requests (the web unit has no network).
Fetched once on the dev PC on 2026-10-23 and committed. `app.css` points at these files
with plain `url()`s, which don't go through `static_url()`, so a new file gets a new name.

## Instrument Sans (OFL, `OFL.txt`)

Variable: weight 400–700, width 75–100%. Two subsets: `latin` and `latin-ext` (ő and ű
are in `latin-ext`).

```
https://fonts.googleapis.com/css2?family=Instrument+Sans:wdth,wght@75..100,400..700&display=swap
```

That CSS (fetched with a desktop browser's User-Agent, or Google sends TTF) names the two
woff2 files; they are saved as `instrument-sans-<subset>-<version>.woff2`.

## Material Symbols Rounded (Apache-2.0, `LICENSE-material-symbols.txt`)

A subset: weight 400, optical size 24, grade 0, `FILL` 0..1 kept (filled tab icons and
the heart), only the icons in `icons.txt`.

```
https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0..1,0&icon_names=<icons.txt, sorted, comma-separated>&display=block
```

**Adding an icon:** add its name to `icons.txt` (the tests check every icon a template
uses is listed there), fetch the CSS again with the new list, save the woff2 it names as
the next number (`symbols-v3.woff2` after v2), point `app.css`'s `@font-face` at it and delete the old
file.
