-- "In short" on an applied job's page (docs/plan-saved-search.md): what the company does
-- and what the job is, written by the AI from the ad. NULL company: the ad doesn't say.
CREATE TABLE posting_briefs (
    posting_id INTEGER PRIMARY KEY REFERENCES postings (id) ON DELETE CASCADE,
    company_hu TEXT,
    company_en TEXT,
    job_hu TEXT NOT NULL,
    job_en TEXT NOT NULL,
    created_at TEXT NOT NULL
);
