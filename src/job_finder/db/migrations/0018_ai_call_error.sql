-- Why an AI call failed (outcome 'error'): the reason, with Anthropic's own message
-- when it sent one, e.g. "HTTP 400: Your credit balance is too low ...". NULL otherwise.
ALTER TABLE ai_calls ADD COLUMN error TEXT;
