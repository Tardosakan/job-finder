# Score

The match score as a strong, signed number: blue when your preferences pull a job up, orange when they push it down.

**You provide:** the score as text with its sign, and `data-sign="up" | "down" | "zero"`. Pick the size by place: `jf-score--lg` (detail header), `--md` (swipe card), `--sm` (List column).

- Always write the sign: `+7`, `0`, `−4`. Use the real minus sign (U+2212), not a hyphen. `display.py` formats with `f"{score:+d}"`, which gives a hyphen: replace it there.
- Figures are tabular and semi-condensed, so a column of scores lines up on the right.
- The score is never positioned absolutely. On the card it sits in the head row; in the detail view it sits in the header and scrolls away with it.
- Color is not the only signal: the sign carries the meaning for anyone who can't tell blue from orange.
