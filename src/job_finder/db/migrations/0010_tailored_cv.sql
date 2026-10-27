-- Phase 9c: the CV tailored to one liked job, and the request kinds that make it.

-- One per liked job (decision). cv: the TailoredCV JSON. confirmed: the paths of
-- yellow items the author confirmed. problems: rule failures the worker found, as
-- strings keys. pdf: rendered from cv, NULL after an edit or once sent.
CREATE TABLE tailored_cvs (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    decision_id INTEGER NOT NULL UNIQUE REFERENCES decisions (id) ON DELETE CASCADE,
    master_cv_id INTEGER REFERENCES master_cvs (id) ON DELETE SET NULL,
    language TEXT NOT NULL CHECK (language IN ('hu', 'en')),
    section_set TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('draft', 'rendering', 'approved', 'sent')),
    cv TEXT NOT NULL,
    confirmed TEXT NOT NULL DEFAULT '[]',
    problems TEXT NOT NULL DEFAULT '[]',
    pdf BLOB,
    pages INTEGER,
    created_at TEXT NOT NULL,
    approved_at TEXT,
    sent_at TEXT
);

-- SQLite cannot change a CHECK, so ai_requests is rebuilt with the same columns plus
-- decision_id (cv_tailor) and tailored_id (cv_render). Nothing references it.
CREATE TABLE ai_requests_new (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    kind TEXT NOT NULL
        CHECK (kind IN ('cv_import', 'cv_translate', 'cv_tailor', 'cv_render')),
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
INSERT INTO ai_requests_new (id, profile_id, kind, status, input, input_name,
    source_cv_id, result_cv_id, error, created_at, started_at, finished_at)
SELECT id, profile_id, kind, status, input, input_name,
    source_cv_id, result_cv_id, error, created_at, started_at, finished_at
FROM ai_requests;
DROP TABLE ai_requests;
ALTER TABLE ai_requests_new RENAME TO ai_requests;
CREATE INDEX ai_requests_queue ON ai_requests (status, id);

-- Whether a liked job starts a tailored CV by itself.
ALTER TABLE profiles ADD COLUMN cv_after_like INTEGER NOT NULL DEFAULT 1;
