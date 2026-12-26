CREATE TABLE IF NOT EXISTS m1_sessions (
  owner TEXT PRIMARY KEY, context TEXT NOT NULL, expires INTEGER NOT NULL,
  facts TEXT NOT NULL DEFAULT '{}', pending TEXT, busy TEXT, lease INTEGER DEFAULT 0,
  revision INTEGER NOT NULL DEFAULT 0, fingerprint TEXT, answer TEXT
);
CREATE INDEX IF NOT EXISTS m1_session_expiry ON m1_sessions(expires);
CREATE TABLE IF NOT EXISTS m1_turns (
  owner TEXT REFERENCES m1_sessions(owner) ON DELETE CASCADE,
  turn TEXT NOT NULL, digest TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(owner,turn)
);
CREATE TRIGGER IF NOT EXISTS m1_remember_turn AFTER UPDATE OF revision ON m1_sessions
BEGIN
  INSERT INTO m1_turns VALUES (NEW.owner, OLD.busy, NEW.fingerprint, NEW.answer);
END;
-- 3D views that were asked for but do not exist yet. Holds no driver data.
CREATE TABLE IF NOT EXISTS view_wishes (
  part TEXT PRIMARY KEY, times INTEGER NOT NULL, last INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS budget_counters (bucket TEXT PRIMARY KEY, used INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS budget_expiry ON budget_counters(expires);
