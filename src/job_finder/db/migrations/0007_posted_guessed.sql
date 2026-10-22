-- Ad-age penalty: a profession.hu card date like "Szeptember 30." has a guessed year.

-- 1: posted_on's year was guessed, so ranking doesn't trust it (docs/plan-ad-age.md).
ALTER TABLE postings ADD COLUMN posted_on_guessed INTEGER NOT NULL DEFAULT 0
    CHECK (posted_on_guessed IN (0, 1));

-- Stored profession.hu dates: the card text decides (posted_year_guessed(), registered
-- by migrate()). A date without its text can't be checked: distrust it.
UPDATE postings SET posted_on_guessed = 1
 WHERE source = 'profession' AND posted_on IS NOT NULL
   AND (posted_text IS NULL OR posted_year_guessed(posted_text));
