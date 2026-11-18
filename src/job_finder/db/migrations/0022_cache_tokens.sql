-- Prompt caching: the tokens each AI call wrote to and read from Anthropic's cache,
-- priced apart from plain input (a 1 h write is 2x input, a read 0.05-0.1x).
ALTER TABLE ai_calls ADD COLUMN cache_write_tokens INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ai_calls ADD COLUMN cache_read_tokens INTEGER NOT NULL DEFAULT 0;
