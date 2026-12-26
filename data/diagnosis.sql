CREATE TABLE IF NOT EXISTS m1_tasks (
  owner TEXT NOT NULL, id TEXT NOT NULL, context TEXT NOT NULL, version INTEGER NOT NULL,
  state TEXT NOT NULL, payload TEXT NOT NULL, expires INTEGER NOT NULL, message TEXT,
  PRIMARY KEY(owner,id)
);
CREATE INDEX IF NOT EXISTS m1_task_expiry ON m1_tasks(expires);
CREATE TABLE IF NOT EXISTS m1_messages (
  owner TEXT NOT NULL, message TEXT NOT NULL, task TEXT NOT NULL, payload TEXT NOT NULL,
  PRIMARY KEY(owner,message), FOREIGN KEY(owner,task) REFERENCES m1_tasks(owner,id) ON DELETE CASCADE
);
CREATE TRIGGER IF NOT EXISTS m1_initial_message AFTER INSERT ON m1_tasks
WHEN NEW.message IS NOT NULL
BEGIN
  INSERT INTO m1_messages VALUES (NEW.owner, NEW.message, NEW.id, NEW.payload);
END;
CREATE TRIGGER IF NOT EXISTS m1_resume_message AFTER UPDATE OF version ON m1_tasks
WHEN NEW.message IS NOT NULL
BEGIN
  INSERT INTO m1_messages VALUES (NEW.owner, NEW.message, NEW.id, NEW.payload);
END;
