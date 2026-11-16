-- A daily AI limit per account (docs/plan-daily-limit.md): each worker call names its
-- account, so the worker can add up what the account spent today before the next one.
ALTER TABLE ai_calls ADD COLUMN profile_id INTEGER REFERENCES profiles (id) ON DELETE SET NULL;
CREATE INDEX ai_calls_profile_at ON ai_calls (profile_id, at);
-- The account's limit in US dollars a day; NULL: the settings default.
ALTER TABLE profiles ADD COLUMN daily_limit_usd REAL
    CHECK (daily_limit_usd IS NULL OR daily_limit_usd >= 0);
