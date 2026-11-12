-- Filters as a form: the five sections as JSON on the account, and where the account
-- stands: empty (nothing yet), filled (drafted from the CV, not yet looked at),
-- confirmed (the person said it looks right). Accounts that already have preferences
-- count as confirmed.
ALTER TABLE profiles ADD COLUMN filters TEXT;
ALTER TABLE profiles ADD COLUMN filters_state TEXT NOT NULL DEFAULT 'empty'
    CHECK (filters_state IN ('empty', 'filled', 'confirmed'));
UPDATE profiles SET filters_state = 'confirmed'
    WHERE id IN (SELECT DISTINCT profile_id FROM preferences);

-- SQLite cannot change a CHECK, so ai_requests is rebuilt as in 0012.
CREATE TABLE ai_requests_new (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (
        kind IN ('cv_import', 'cv_translate', 'cv_tailor', 'cv_render', 'cv_mirror',
                 'filters_draft')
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
