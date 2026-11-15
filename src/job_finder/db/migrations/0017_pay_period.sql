-- How the profile wants pay shown: per hour, week, month or year (Me → Pay; the phone's
-- Settings). The server converts every salary into it (job_finder/pay.py).
ALTER TABLE profiles ADD COLUMN pay_period TEXT NOT NULL DEFAULT 'month'
    CHECK (pay_period IN ('hour', 'week', 'month', 'year'));
