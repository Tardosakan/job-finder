# Salary

The salary as one clear figure with its basis underneath: what the employer pays, then whether that is gross or net and per what.

**You provide:** the amount (or range), and a basis line built from the source's own words.

- When minimum and maximum are equal, show **one** number: `650 000 Ft`, never `600e – 600e` or `650 000 – 650 000`.
- Write full numbers with a no-break space every three digits (`650&nbsp;000`), and `Ft` after them in the smaller unit style. Never `600e` or `600k` on screen.
- Range: `600 000 – 750 000 Ft` with an en dash and spaces. Open ranges: `from 550 000 Ft`, `up to 800 000 Ft`.
- Basis line: "Gross per month" for *Br.*, "Net per month" for *Nettó*, "Per hour" when the ad says *óra*. When the number came from the AI reading the ad: "From the ad text, gross or net not stated".
- No salary: "Salary not posted" in the muted style, no figure.
- The card's salary text is parsed into amount + basis (`parse_card_salary()` in `display.py`) instead of printed word for word, so the Hungarian abbreviations stay out of the English UI. Text that doesn't parse is shown as written, with the basis "As the ad says".
