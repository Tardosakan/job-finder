-- Phase 5: full ad text, AI extractions and the API call log.

ALTER TABLE postings ADD COLUMN closed_at TEXT;

CREATE TABLE posting_details (
    posting_id INTEGER PRIMARY KEY REFERENCES postings (id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    text TEXT,
    structured TEXT NOT NULL DEFAULT '{}',
    posted_on TEXT,
    valid_through TEXT,
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);

CREATE TABLE extractions (
    id INTEGER PRIMARY KEY,
    posting_id INTEGER NOT NULL REFERENCES postings (id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    facts TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (posting_id, prompt_version)
);

CREATE TABLE ai_calls (
    id INTEGER PRIMARY KEY,
    run_id INTEGER REFERENCES runs (id) ON DELETE SET NULL,
    posting_id INTEGER REFERENCES postings (id) ON DELETE SET NULL,
    purpose TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'invalid', 'error')),
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    at TEXT NOT NULL
);

ALTER TABLE runs ADD COLUMN ads_fetched INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN ads_failed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN facts_extracted INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN facts_failed INTEGER NOT NULL DEFAULT 0;
