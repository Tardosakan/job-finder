-- Phase 8a step 2: alert emails, and which adapters ran under which terms.

-- The alert email's lines for a job: the AI reads them when no ad page is fetched.
ALTER TABLE postings ADD COLUMN alert_text TEXT;

-- 'alert': the text is the email's, so a page replaces it once ad pages are fetched.
ALTER TABLE posting_details ADD COLUMN origin TEXT NOT NULL DEFAULT 'page'
    CHECK (origin IN ('page', 'alert'));

CREATE TABLE run_sources (
    run_id INTEGER NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    display_name TEXT NOT NULL,
    terms_status TEXT NOT NULL,
    forbidden INTEGER NOT NULL CHECK (forbidden IN (0, 1)),
    PRIMARY KEY (run_id, source)
);
