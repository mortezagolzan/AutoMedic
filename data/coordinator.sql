CREATE TABLE sessions (owner TEXT PRIMARY KEY, context TEXT NOT NULL, expires INTEGER NOT NULL, facts TEXT NOT NULL DEFAULT '{}', pending TEXT, busy TEXT, lease INTEGER DEFAULT 0);
CREATE INDEX session_expiry ON sessions(expires);
CREATE TABLE turns (owner TEXT REFERENCES sessions(owner) ON DELETE CASCADE, turn TEXT NOT NULL, digest TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(owner,turn));
CREATE TABLE budget_counters (bucket TEXT PRIMARY KEY, used INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX budget_expiry ON budget_counters(expires);
