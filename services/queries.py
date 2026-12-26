"""Fixed operations shared between SQLite and the D1 binding."""

QUERIES = {
    "knowledge": {
        "search": """
 SELECT record FROM evidence JOIN evidence_fts ON evidence.id=evidence_fts.id
 WHERE evidence_fts MATCH ? AND json_extract(record,'$.vehicle.year')=CAST(? AS INTEGER)
 AND json_extract(record,'$.vehicle.make')=? AND json_extract(record,'$.vehicle.model')=?
 AND (?='' OR json_extract(record,'$.vehicle.engine')=?)
 AND (?='' OR ? IN (SELECT value FROM json_each(record,'$.vehicle.platforms')))
 LIMIT 1
""",
    },
    "coordinator": {
        "start": "INSERT INTO m1_sessions(owner,context,expires) VALUES(?,?,?) RETURNING owner",
        "session": """
            SELECT s.context,s.owner,s.facts,s.pending,s.revision,s.busy,s.lease,t.digest,t.response
            FROM m1_sessions s LEFT JOIN m1_turns t ON t.owner=s.owner AND t.turn=?
            WHERE s.owner=? AND s.expires>unixepoch()
        """,
        "reset": "DELETE FROM m1_sessions WHERE owner=? RETURNING owner",
        "claim": """
            UPDATE m1_sessions SET busy=?,lease=unixepoch()+45
            WHERE owner=? AND revision=? AND expires>unixepoch()
            AND (busy IS NULL OR lease<=unixepoch()) RETURNING owner
        """,
        "finish": """
            UPDATE m1_sessions SET facts=?,pending=?,expires=?,fingerprint=?,answer=?,
            busy=NULL,revision=revision+1 WHERE owner=? AND busy=? AND revision=?
            AND expires>unixepoch() RETURNING owner
        """,
        "release": "UPDATE m1_sessions SET busy=NULL WHERE owner=? AND busy=? AND revision=?",
    },
    "diagnosis": {
        "message": """
            SELECT m.payload FROM m1_messages m JOIN m1_tasks t ON t.owner=m.owner AND t.id=m.task
            WHERE m.owner=? AND m.message=? AND t.expires>unixepoch()
        """,
        "task": "SELECT * FROM m1_tasks WHERE owner=? AND id=? AND expires>unixepoch()",
        "insert": "INSERT INTO m1_tasks VALUES(?,?,?,1,?,?,?,?) RETURNING id",
        "advance": """
            UPDATE m1_tasks SET state=?,version=version+1,payload=?,expires=?,message=?
            WHERE owner=? AND id=? AND version=? AND expires>unixepoch() RETURNING id
        """,
    },
}
