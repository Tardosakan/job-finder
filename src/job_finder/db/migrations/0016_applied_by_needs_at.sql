-- Who marked a job applied (0014) only together with when. A CHECK would mean rebuilding
-- decisions, and with foreign_keys on, its DROP TABLE would delete every tailored CV and
-- AI request that hangs off a decision: so two triggers refuse it instead. Old marks
-- (applied_at set, applied_by NULL) stay allowed. A who without a when means nothing, so
-- it is cleared first (none expected: the only writer sets both).
UPDATE decisions SET applied_by = NULL WHERE applied_at IS NULL AND applied_by IS NOT NULL;

CREATE TRIGGER decisions_applied_by_needs_at_insert BEFORE INSERT ON decisions
WHEN NEW.applied_by IS NOT NULL AND NEW.applied_at IS NULL
BEGIN
    SELECT RAISE(ABORT, 'applied_by needs applied_at');
END;

CREATE TRIGGER decisions_applied_by_needs_at_update
BEFORE UPDATE OF applied_by, applied_at ON decisions
WHEN NEW.applied_by IS NOT NULL AND NEW.applied_at IS NULL
BEGIN
    SELECT RAISE(ABORT, 'applied_by needs applied_at');
END;
