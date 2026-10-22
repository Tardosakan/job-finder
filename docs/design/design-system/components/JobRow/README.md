# JobRow

One job as a compact row in List: score in its own column, then title, company and place, and salary.

**You provide:** score and sign, title, one meta line (company, place, work mode), the salary in short form, and, for the Hidden filter, each hide reason.

- The score column is 44 px wide and right-aligned, so signs and digits line up down the list.
- Rows sit in one `jf-list` group with hairlines between them, not as separate cards.
- Tap opens the detail view. Rows never react to a sideways swipe.
- Hidden rows show why under the salary, in the pass color with `visibility_off`, without a tap: the Hidden filter is for spotting a wrong hide rule.
- Salary here is the short form of `Salary`: amount plus "gross" or "net", no period.
