"""Append-only local analyst decisions, separate from the source database."""
import sqlite3,re
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path

STATES=('pending','investigate','reviewed','dismissed')
class Conflict(ValueError):pass

class Journal:
    def __init__(self,path):
        self.path=Path(path).resolve()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS decision(review_id TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL,recorded_at TEXT NOT NULL,PRIMARY KEY(review_id,revision))')
    def connect(self):
        db=sqlite3.connect(self.path,timeout=5);db.row_factory=sqlite3.Row
        return db
    def get(self,key):
        with closing(self.connect()) as db:
            rows=[dict(r) for r in db.execute('SELECT revision,state,note,recorded_at FROM decision WHERE review_id=? ORDER BY revision',(key,))]
        return {'current':rows[-1] if rows else {'revision':0,'state':'pending','note':'','recorded_at':None},'history':rows}
    def save(self,key,state,note,expected):
        if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{64}',key):raise ValueError('Invalid review identity')
        if state not in STATES or not isinstance(note,str) or len(note)>2000 or type(expected) is not int or expected<0:raise ValueError('Invalid decision')
        if state in ('reviewed','dismissed') and not note.strip():raise ValueError('A decision note is required')
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT max(revision) FROM decision WHERE review_id=?',(key,)).fetchone()
            current=row[0] or 0
            if current!=expected:raise Conflict('Decision changed; reload the record')
            db.execute('INSERT INTO decision VALUES (?,?,?,?,?)',(key,current+1,state,note.strip(),datetime.now(timezone.utc).isoformat()))
        return self.get(key)
