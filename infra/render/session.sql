-- Both service schemas live in one D1 database. Reset also revokes private tasks.
CREATE TRIGGER IF NOT EXISTS m1_forget_tasks AFTER DELETE ON m1_sessions
BEGIN
  DELETE FROM m1_tasks WHERE owner=OLD.owner;
END;
CREATE TRIGGER IF NOT EXISTS m1_require_session BEFORE INSERT ON m1_tasks
WHEN NOT EXISTS (SELECT 1 FROM m1_sessions WHERE owner=NEW.owner AND expires>unixepoch())
BEGIN
  SELECT RAISE(ABORT, 'Session expired');
END;
