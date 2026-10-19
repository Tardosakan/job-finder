-- Phase 7: swipe decisions with a ranking snapshot, and the run that first stored each posting.

ALTER TABLE postings ADD COLUMN first_run_id INTEGER REFERENCES runs (id) ON DELETE SET NULL;

-- reasons: a JSON list of {"action", "points", "text"} in Ranking.reasons order.
CREATE TABLE decisions (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    posting_id INTEGER NOT NULL REFERENCES postings (id) ON DELETE CASCADE,
    swipe TEXT NOT NULL CHECK (swipe IN ('like', 'pass')),
    decided_at TEXT NOT NULL,
    score INTEGER NOT NULL,
    hidden INTEGER NOT NULL CHECK (hidden IN (0, 1)),
    reasons TEXT NOT NULL DEFAULT '[]',
    facts_source TEXT NOT NULL CHECK (facts_source IN ('ai', 'card')),
    prefs_fingerprint TEXT NOT NULL,
    applied_at TEXT,
    UNIQUE (profile_id, posting_id),
    CHECK (applied_at IS NULL OR swipe = 'like')
);
