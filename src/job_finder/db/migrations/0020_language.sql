-- The language the app speaks to this account (Me → Language). Existing accounts were
-- English; the CLI makes new ones Hungarian unless told otherwise.
ALTER TABLE profiles ADD COLUMN language TEXT NOT NULL DEFAULT 'en'
    CHECK (language IN ('hu', 'en'));
