# JobRow

One job as a compact row in List: score in its own column, then title, company and place, and salary.

**You provide:** score and sign, title, one meta line (company, place, work mode) and the salary in short form.

- The score column is 44 px wide and right-aligned, so signs and digits line up down the list.
- Rows sit in one `jf-list` group with hairlines between them, not as separate cards.
- Tap opens the detail view. Rows never react to a sideways swipe.
- Salary here is the short form of `Salary`: amount plus "gross" or "net", no period.
