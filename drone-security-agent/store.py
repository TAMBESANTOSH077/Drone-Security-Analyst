"""SQLite index: every frame, every object in it, every alert."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE frames(id INTEGER PRIMARY KEY, ts TEXT, zone TEXT, description TEXT, telemetry TEXT);
CREATE TABLE objects(frame_id INTEGER, ts TEXT, zone TEXT, kind TEXT, type TEXT,
                     label TEXT, action TEXT, count INTEGER);
CREATE TABLE alerts(id INTEGER PRIMARY KEY, incident INTEGER, frame_id INTEGER, ts TEXT, zone TEXT,
                    label TEXT, severity TEXT, score INTEGER, message TEXT, reasons TEXT, action TEXT);
CREATE INDEX i_frames_ts ON frames(ts);
CREATE INDEX i_objects_ts ON objects(ts);
CREATE INDEX i_objects_label ON objects(label);
CREATE INDEX i_objects_type ON objects(type);
"""


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def rows(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args)]

    def add_frame(self, frame, objects):
        ts, tel = frame["ts"].isoformat(), frame["telemetry"]
        fid = self.db.execute("INSERT INTO frames(ts,zone,description,telemetry) VALUES(?,?,?,?)",
                              (ts, tel["zone"], frame["description"], json.dumps(tel))).lastrowid
        self.db.executemany("INSERT INTO objects VALUES(?,?,?,?,?,?,?,?)",
                            [(fid, ts, tel["zone"], o["kind"], o["type"], o["label"], o["action"], o["count"])
                             for o in objects])
        return fid

    def add_alert(self, a):
        self.db.execute("INSERT INTO alerts(incident,frame_id,ts,zone,label,severity,score,message,reasons,action)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (a["incident"], a["frame_id"], a["ts"].isoformat(), a["zone"], a["label"], a["severity"],
                         a["score"], a["message"], json.dumps(a["reasons"]), a["action"]))

    def search(self, text="", start="00:00", end="23:59", zone=None):
        """Frames in a time range whose objects match `text` (label, type or kind)."""
        sql = ("SELECT DISTINCT f.id, f.ts, f.zone, f.description FROM frames f "
               "LEFT JOIN objects o ON o.frame_id=f.id WHERE substr(f.ts,12,5) BETWEEN ? AND ?")
        args = [start, end]
        if text:
            like = f"%{text.lower()}%"
            sql += " AND (lower(o.label) LIKE ? OR o.type LIKE ? OR o.kind LIKE ?)"
            args += [like] * 3
        if zone:
            sql += " AND f.zone=?"
            args.append(zone)
        return self.rows(sql + " ORDER BY f.ts", args)

    def alerts(self):
        out = self.rows("SELECT * FROM alerts ORDER BY ts, id")
        for a in out:
            a["reasons"] = json.loads(a["reasons"])
        return out
