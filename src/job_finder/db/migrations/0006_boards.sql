-- Phase 8b: ATS job boards and the place filter.

-- The full ad from a board's feed: the AI reads it, no ad page is fetched.
ALTER TABLE postings ADD COLUMN feed_text TEXT;

-- 1: a remote job whose region the source doesn't state (kept, and marked).
ALTER TABLE postings ADD COLUMN place_unclear INTEGER NOT NULL DEFAULT 0
    CHECK (place_unclear IN (0, 1));

-- Cards the place filter dropped before storing (never stored, fetched or read).
ALTER TABLE run_searches ADD COLUMN cards_outside INTEGER NOT NULL DEFAULT 0;

-- Duplicate groups are read on every feed load (a swipe covers its whole group).
CREATE INDEX postings_duplicate_of ON postings (duplicate_of);
