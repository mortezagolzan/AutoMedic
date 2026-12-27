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
        # One row when recall data is loaded, even if nothing matches.
        "recalls": """
 SELECT json_extract(c.manifest,'$.retrievedAt') AS retrieved,
 (SELECT json_group_array(json(record)) FROM (
   SELECT json_remove(r.record,'$.vehicles') AS record FROM recall_vehicles v JOIN recalls r ON r.version=v.version AND r.id=v.id
   WHERE v.version=a.version AND v.make=? AND v.model=? AND v.year=? AND (?='' OR v.system=?)
   GROUP BY r.id ORDER BY r.id DESC LIMIT 40)) AS records
 FROM corpus_active a JOIN corpus_versions c ON c.source=a.source AND c.version=a.version
 WHERE a.source='transport-canada-recalls'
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
        # Which 3D views drivers needed that do not exist yet. Nothing links it to a chat.
        "wish": """
            INSERT INTO view_wishes(part,times,last) VALUES(?,1,unixepoch())
            ON CONFLICT(part) DO UPDATE SET times=times+1,last=unixepoch() RETURNING part
        """,
        "release": "UPDATE m1_sessions SET busy=NULL WHERE owner=? AND busy=? AND revision=?",
    },
    "shops": {
        # Always one row: every time that is taken, and this chat's own bookings.
        "diary": """
            SELECT (SELECT json_group_array(json_array(shop,starts)) FROM demo_bookings
              WHERE cancelled IS NULL AND starts>unixepoch()) AS taken,
            (SELECT json_group_array(json_object('id',id,'shop',shop,'service',service,'starts',starts))
              FROM demo_bookings WHERE owner=? AND cancelled IS NULL AND starts>unixepoch()) AS yours
        """,
        "booking": "SELECT cancelled FROM demo_bookings WHERE id=? AND owner=?",
        # The unique index decides who gets a time that two drivers want.
        "book": """
            INSERT INTO demo_bookings(id,owner,shop,service,starts,created)
            SELECT ?,?,?,?,?,unixepoch()
            WHERE (SELECT count(*) FROM demo_bookings WHERE created>unixepoch()-86400)<?
            AND (SELECT count(*) FROM demo_bookings
              WHERE owner=? AND cancelled IS NULL AND starts>unixepoch())<?
            ON CONFLICT DO NOTHING RETURNING id
        """,
        "cancel": """
            UPDATE demo_bookings SET cancelled=unixepoch()
            WHERE id=? AND owner=? AND cancelled IS NULL RETURNING id
        """,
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
