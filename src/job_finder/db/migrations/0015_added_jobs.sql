-- Jobs added by hand (docs/plan-add-job.md): a posting owned by one account, which
-- the collector, the feed and dedup never touch. Found postings keep owner_id NULL.
ALTER TABLE postings ADD COLUMN owner_id INTEGER REFERENCES profiles (id) ON DELETE CASCADE;
CREATE INDEX postings_owner ON postings (owner_id) WHERE owner_id IS NOT NULL;
-- 1 once the author set the title by hand: the worker's reading never overwrites it
-- (a fallback title from the paste is 0, so Try again asks the AI again).
ALTER TABLE postings ADD COLUMN title_edited INTEGER NOT NULL DEFAULT 0
    CHECK (title_edited IN (0, 1));

-- SQLite cannot change a CHECK, so ai_requests is rebuilt as in 0013, with job_read.
CREATE TABLE ai_requests_new (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (
        kind IN ('cv_import', 'cv_translate', 'cv_tailor', 'cv_render', 'cv_mirror',
                 'filters_draft', 'job_read')
    ),
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'done', 'failed', 'refused')),
    input BLOB,
    input_name TEXT,
    source_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE CASCADE,
    result_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE SET NULL,
    decision_id INTEGER REFERENCES decisions (id) ON DELETE CASCADE,
    tailored_id INTEGER REFERENCES tailored_cvs (id) ON DELETE CASCADE,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
INSERT INTO ai_requests_new SELECT * FROM ai_requests;
DROP TABLE ai_requests;
ALTER TABLE ai_requests_new RENAME TO ai_requests;
CREATE INDEX ai_requests_queue ON ai_requests (status, id);
