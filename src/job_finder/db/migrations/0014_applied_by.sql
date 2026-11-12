-- Who marked a job applied: 'email' (a "you applied" email, phase 9e) or 'hand' (Mark
-- applied in the app or the web). The phone announces only the email ones. Rows applied
-- before this migration stay NULL: some were by email, some by hand, and the DB can't
-- tell, so they are never announced.
ALTER TABLE decisions ADD COLUMN applied_by TEXT
    CHECK (applied_by IN ('email', 'hand'));
