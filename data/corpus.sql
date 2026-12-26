-- Every import is a complete version. One pointer selects the live one, so rollback is one update.
CREATE TABLE IF NOT EXISTS corpus_versions (
  source TEXT NOT NULL, version TEXT NOT NULL, records INTEGER NOT NULL, manifest TEXT NOT NULL,
  PRIMARY KEY(source,version)
);
CREATE TABLE IF NOT EXISTS corpus_active (
  source TEXT PRIMARY KEY, version TEXT NOT NULL, previous TEXT,
  FOREIGN KEY(source,version) REFERENCES corpus_versions(source,version)
);
CREATE TABLE IF NOT EXISTS recalls (
  version TEXT NOT NULL, id TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(version,id)
);
CREATE TABLE IF NOT EXISTS recall_vehicles (
  version TEXT NOT NULL, make TEXT NOT NULL, model TEXT NOT NULL, year INTEGER NOT NULL,
  system TEXT NOT NULL, id TEXT NOT NULL,
  PRIMARY KEY(version,make,model,year,system,id),
  FOREIGN KEY(version,id) REFERENCES recalls(version,id) ON DELETE CASCADE
);
