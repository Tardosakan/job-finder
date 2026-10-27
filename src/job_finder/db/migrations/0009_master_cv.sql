-- Phase 9b: the master CV, and the request rows the worker picks up.

-- One draft and one approved CV per account and language. contact holds the contact
-- details apart from cv, so no later AI call gets them. unsure: a JSON list of paths
-- (experience[1].end) the AI read with doubt.
CREATE TABLE master_cvs (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    language TEXT NOT NULL CHECK (language IN ('hu', 'en')),
    status TEXT NOT NULL CHECK (status IN ('draft', 'approved')),
    origin TEXT NOT NULL CHECK (origin IN ('import', 'translation')),
    cv TEXT NOT NULL,
    contact TEXT NOT NULL,
    unsure TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    approved_at TEXT,
    UNIQUE (profile_id, language, status)
);

-- The web app only writes these, the worker claims them and calls the AI.
-- input: the uploaded PDF (cv_import) until it is deleted. error: a strings key.
CREATE TABLE ai_requests (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('cv_import', 'cv_translate')),
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'done', 'failed', 'refused')),
    input BLOB,
    input_name TEXT,
    source_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE CASCADE,
    result_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE SET NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX ai_requests_queue ON ai_requests (status, id);
