-- Phase 6: the user's preferences (match definition stored as JSON).

CREATE TABLE preferences (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    label TEXT NOT NULL,
    pref_group TEXT NOT NULL,
    match TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('hide', 'push_down', 'boost')),
    weight INTEGER NOT NULL DEFAULT 1 CHECK (weight >= 0),
    negate INTEGER NOT NULL DEFAULT 0,
    on_card INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (profile_id, label)
);
