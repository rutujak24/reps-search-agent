CREATE TABLE IF NOT EXISTS companies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    segment TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL,
    company_id TEXT NOT NULL REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS plays (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL REFERENCES companies(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    file_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    company_id TEXT NOT NULL REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS play_assignments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    play_id TEXT NOT NULL,
    assigned_date TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL,
    completed_at TIMESTAMPTZ NULL
);

CREATE TABLE IF NOT EXISTS reps (
    id TEXT PRIMARY KEY,
    prompt_text TEXT NOT NULL,
    prompt_title TEXT NOT NULL,
    prompt_type TEXT NOT NULL,
    play_id TEXT NOT NULL REFERENCES plays(id),
    company_id TEXT NOT NULL REFERENCES companies(id),
    asset_id TEXT NULL REFERENCES assets(id),
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    rep_id TEXT NOT NULL,
    submitted_at TIMESTAMPTZ NOT NULL,
    submission_type TEXT NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    company_id TEXT NOT NULL REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    company_id TEXT NOT NULL REFERENCES companies(id),
    score INTEGER NOT NULL,
    text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_company ON users(company_id);
CREATE INDEX IF NOT EXISTS idx_plays_company ON plays(company_id);
CREATE INDEX IF NOT EXISTS idx_assignments_user_play ON play_assignments(user_id, play_id);
CREATE INDEX IF NOT EXISTS idx_reps_play_company ON reps(play_id, company_id);
CREATE INDEX IF NOT EXISTS idx_submissions_user_company ON submissions(user_id, company_id);
CREATE INDEX IF NOT EXISTS idx_feedback_submission ON feedback(submission_id);
