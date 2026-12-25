CREATE TABLE tasks (owner TEXT NOT NULL, id TEXT NOT NULL, context TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL, payload TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(owner,id));
CREATE INDEX task_expiry ON tasks(expires);
CREATE TABLE messages (owner TEXT NOT NULL, message TEXT NOT NULL, task TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(owner,message), FOREIGN KEY(owner,task) REFERENCES tasks(owner,id) ON DELETE CASCADE);
