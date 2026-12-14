-- Approve tailored CVs automatically (2026-12-14): the worker approves a new CV with no
-- problem and no red mark; yellow marks are accepted. Off by default.
ALTER TABLE profiles ADD COLUMN auto_approve_cv INTEGER NOT NULL DEFAULT 0
    CHECK (auto_approve_cv IN (0, 1));
