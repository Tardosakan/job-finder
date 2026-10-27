-- Phase 9a: an account is a profile with the Tailscale login that opens it.

-- Stored stripped and casefolded (db/accounts.py). SQLite can't add a UNIQUE column;
-- the partial index does the same, and leaves accounts without a login alone.
ALTER TABLE profiles ADD COLUMN login TEXT;
CREATE UNIQUE INDEX profiles_login ON profiles (login) WHERE login IS NOT NULL;
