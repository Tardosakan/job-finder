-- One job list (docs/superpowers/specs/2026-11-18-job-list-design.md): the jobs an
-- account picked from the built-in list (data/jobs.toml ids), and which search keyword
-- found which posting (a posting found by one of your jobs' keywords is your job).
CREATE TABLE account_jobs (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    job_id TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (profile_id, job_id)
);

CREATE TABLE posting_keywords (
    posting_id INTEGER NOT NULL REFERENCES postings (id) ON DELETE CASCADE,
    keyword TEXT NOT NULL,
    PRIMARY KEY (posting_id, keyword)
);
