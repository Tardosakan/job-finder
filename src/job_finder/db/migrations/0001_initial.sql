-- Phase 1-4 tables. Later phases add theirs as new numbered files.

CREATE TABLE profiles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE saved_searches (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    keyword TEXT NOT NULL,
    max_pages INTEGER NOT NULL DEFAULT 2 CHECK (max_pages BETWEEN 1 AND 5),
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (profile_id, source, keyword)
);

CREATE TABLE postings (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT,
    location TEXT,
    categories TEXT NOT NULL DEFAULT '[]',
    requirements TEXT NOT NULL DEFAULT '[]',
    experience TEXT,
    salary TEXT,
    employment TEXT NOT NULL DEFAULT '[]',
    tags TEXT NOT NULL DEFAULT '[]',
    posted_text TEXT,
    posted_on TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    duplicate_of INTEGER REFERENCES postings (id),
    UNIQUE (source, source_id)
);

CREATE TABLE runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'ok', 'warning', 'failed')),
    new_postings INTEGER NOT NULL DEFAULT 0,
    seen_postings INTEGER NOT NULL DEFAULT 0,
    problems TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE run_searches (
    run_id INTEGER NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    keyword TEXT NOT NULL,
    pages_fetched INTEGER NOT NULL,
    cards_parsed INTEGER NOT NULL,
    parse_errors INTEGER NOT NULL,
    no_results INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    PRIMARY KEY (run_id, source, keyword)
);
