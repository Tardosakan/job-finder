# CvEntry

One repeatable block of the CV form (a job, a school, a language) as a card of fields with its own Remove button.

**You provide:** a heading ("Job 1"), the fields for that kind of entry, and a Remove icon button labelled with the heading.

The CV form asks, in this order: name, phone, email, town (not a full address), photo (optional), education with years, work experience, languages with level and any language exam, skills, driving licence, date of birth (optional).

- Work experience entries: Company, Role, From/To years, What you did (3 or 4 lines).
- Education entries: School, Qualification, From/To years. Language entries: Language, Level (select), Exam (optional, e.g. "ECL B2, 2023").
- Below the last entry, a text button adds another: "Add another job", "Add another school", "Add a language".
- The entry sits on `surface-card`, so it sets `--field-ground: var(--surface-card)` for the field labels.
