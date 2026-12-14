-- Apply values worked out per job (docs/plan-apply-values.md). Expected salary:
-- "suggest" (from this ad's range or similar ads, falling back to apply_salary) or
-- "fixed" (always apply_salary). Earliest start: "now", "notice" (apply_start_weeks
-- from today), "date" (apply_start_date, ISO) or "text" (apply_start as written).
ALTER TABLE profiles ADD COLUMN apply_salary_mode TEXT NOT NULL DEFAULT 'suggest'
    CHECK (apply_salary_mode IN ('suggest', 'fixed'));
ALTER TABLE profiles ADD COLUMN apply_start_mode TEXT NOT NULL DEFAULT 'text'
    CHECK (apply_start_mode IN ('now', 'notice', 'date', 'text'));
ALTER TABLE profiles ADD COLUMN apply_start_weeks INTEGER NOT NULL DEFAULT 2
    CHECK (apply_start_weeks BETWEEN 0 AND 26);
ALTER TABLE profiles ADD COLUMN apply_start_date TEXT;
