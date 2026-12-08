"""Immutable source reports, conservative extraction and disclosure-time comparisons."""
import hashlib, json, re, sqlite3
from datetime import date, datetime
from pathlib import Path
from .extract import table_candidates,planned_closing,legacy_closing,continued_ratings,continued_closing,PERFORMANCE,RISK

FIELDS={'closing_date':'Current Closing Date','objective_rating':'Progress towards achievement of PDO','implementation_rating':'Overall Implementation Progress (IP)','risk_rating':'Overall Risk Rating'}
RATINGS=('Highly Satisfactory','Moderately Satisfactory','Moderately Unsatisfactory','Highly Unsatisfactory','Satisfactory','Unsatisfactory','Substantial','Moderate','High','Low')
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS report (id TEXT PRIMARY KEY,project TEXT NOT NULL, title TEXT NOT NULL,doc_date TEXT NOT NULL, disclosed TEXT, url TEXT NOT NULL, fingerprint TEXT NOT NULL, metadata TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS page(report_id TEXT REFERENCES report(id), number INTEGER,text TEXT NOT NULL,PRIMARY KEY(report_id,number));
CREATE TABLE IF NOT EXISTS candidate(report_id TEXT REFERENCES report(id), field TEXT, value TEXT, page INTEGER, quote TEXT, PRIMARY KEY(report_id,field,page,quote));
CREATE TABLE IF NOT EXISTS layout_page(report_id TEXT REFERENCES report(id), number INTEGER,text TEXT NOT NULL,PRIMARY KEY(report_id,number));
CREATE TABLE IF NOT EXISTS catalogue_observation (report_id TEXT REFERENCES report(id), sha256 TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(report_id,sha256));
CREATE INDEX IF NOT EXISTS report_history ON report(project,disclosed,doc_date);
'''
def connect(path):
    db=sqlite3.connect(path);db.row_factory=sqlite3.Row;db.executescript(SCHEMA);return db

def iso(value):
    if value is None or value=='':return None
    if not isinstance(value,str):raise ValueError('Date must be a string')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T.*)?',value):return date.fromisoformat(value[:10]).isoformat()
    for fmt in ('%d-%b-%Y','%d %b %Y','%d-%B-%Y'):
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    raise ValueError('Unsupported date: '+value)

def _extract(pages,layout_pages=None):
    yield from table_candidates(pages)
    if layout_pages is not None:
        yield from table_candidates(layout_pages)
        yield from planned_closing(layout_pages,iso)
        yield from legacy_closing(layout_pages,iso)
        yield from continued_ratings(layout_pages)
        yield from continued_closing(layout_pages,iso)
    for num,text in enumerate(pages,1):
        # Only explicitly labelled single-line fields; no guessing table columns.
        for line in text.splitlines():
            for field,label in FIELDS.items():
                m=re.fullmatch(r'\s*'+re.escape(label)+r'\s*:\s*(.*?)\s*',line,re.I)
                if not m:continue
                raw=m[1]
                try:
                    value=iso(raw) if field=='closing_date' else next((r for r in (RISK if field=='risk_rating' else PERFORMANCE) if r.casefold()==raw.casefold()),None)
                except ValueError:continue
                if value:yield dict(field=field,value=value,page=num,quote=line.strip())

def extract(pages,layout_pages=None):
    seen=set()
    for row in _extract(pages,layout_pages):
        key=(row['field'],row['value'],row['page'],row['quote'])
        if key not in seen:
            seen.add(key);yield row

def ingest(db,meta,pages,raw,layout_pages=None):
    if not re.fullmatch(r'P\d{6}|DEMO-\d+',meta['project']):raise ValueError('Invalid project ID')
    if not meta['id'] or not isinstance(meta['id'],str):raise ValueError('Report ID required')
    if not pages or any(not isinstance(p,str) for p in pages):raise ValueError('Pages required')
    if layout_pages is not None and (len(layout_pages)!=len(pages) or any(not isinstance(p,str) for p in layout_pages)):raise ValueError('Layout page mismatch')
    doc=iso(meta['doc_date']);disclosed=iso(meta.get('disclosed'))
    if not doc:raise ValueError('Document date required')
    if disclosed and disclosed<doc:raise ValueError('Disclosure predates document; investigate metadata')
    fingerprint=hashlib.sha256(raw).hexdigest();canonical=json.dumps(meta,sort_keys=True,ensure_ascii=False)
    old=db.execute('SELECT fingerprint,metadata FROM report WHERE id=?',(meta['id'],)).fetchone()
    if old:
        prior=json.loads(old['metadata'])
        identity=lambda m:(m['project'],iso(m['doc_date']),iso(m.get('disclosed')))
        if old['fingerprint']!=fingerprint or identity(prior)!=identity(meta):raise ValueError('Immutable report identity conflict')
        if meta.get('catalogue_sha256'):
            with db:db.execute('INSERT OR IGNORE INTO catalogue_observation VALUES (?,?,?)',(meta['id'],meta['catalogue_sha256'],canonical))
        return False
    with db:
        db.execute('INSERT INTO report VALUES (?,?,?,?,?,?,?,?)',(meta['id'],meta['project'],meta['title'],doc,disclosed,meta.get('url',''),fingerprint,canonical))
        if meta.get('catalogue_sha256'):db.execute('INSERT INTO catalogue_observation VALUES (?,?,?)',(meta['id'],meta['catalogue_sha256'],canonical))
        db.executemany('INSERT INTO page VALUES (?,?,?)',[(meta['id'],i,p) for i,p in enumerate(pages,1)])
        if layout_pages is not None:db.executemany('INSERT INTO layout_page VALUES (?,?,?)',[(meta['id'],i,p) for i,p in enumerate(layout_pages,1)])
        db.executemany('INSERT OR IGNORE INTO candidate VALUES (?,?,?,?,?)',[(meta['id'],c['field'],c['value'],c['page'],c['quote']) for c in extract(pages,layout_pages)])
    return True

def report(db,id):
    row=dict(db.execute('SELECT * FROM report WHERE id=?',(id,)).fetchone());row['metadata']=json.loads(row['metadata'])
    fields={}
    for key in FIELDS:
        evidence=[dict(r) for r in db.execute('SELECT value,page,quote FROM candidate WHERE report_id=? AND field=? ORDER BY page,quote',(id,key))]
        values=sorted({c['value'] for c in evidence})
        fields[key]={'status':'resolved' if len(values)==1 else 'ambiguous' if values else 'unavailable','value':values[0] if len(values)==1 else None,'evidence':evidence}
    row['catalogue_observations']=db.execute('SELECT count(*) FROM catalogue_observation WHERE report_id=?',(id,)).fetchone()[0]
    row['fields']=fields;row['page_count']=db.execute('SELECT count(*) FROM page WHERE report_id=?',(id,)).fetchone()[0]
    return row

def history(db,project,cutoff):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    return [report(db,r[0]) for r in db.execute('SELECT id FROM report WHERE project=? AND disclosed IS NOT NULL AND disclosed<=? ORDER BY doc_date,disclosed,id',(project,cutoff))]

def compare(a,b):
    if a['project']!=b['project']:raise ValueError('Cross-project comparison')
    if a['doc_date']>=b['doc_date']:raise ValueError('Reports must have distinct chronological dates')
    rows=[]
    for field in FIELDS:
        x,y=a['fields'][field],b['fields'][field]
        if x['status']!='resolved' or y['status']!='resolved':status='unresolved'
        else:status='unchanged' if x['value']==y['value'] else 'changed'
        rows.append({'field':field,'label':FIELDS[field],'earlier':x,'later':y,'status':status})
    return rows

def export(db):
    projects=[]
    for p in db.execute('SELECT DISTINCT project FROM report ORDER BY project'):
        reports=[report(db,r[0]) for r in db.execute('SELECT id FROM report WHERE project=? ORDER BY doc_date,disclosed,id',(p[0],))]
        projects.append({'id':p[0],'title':reports[-1]['metadata'].get('project_title',p[0]),'reports':reports})
    modes={p['id'].startswith('DEMO-') for p in projects}
    if len(modes)>1:raise ValueError('Do not combine example reports and source reports')
    return {'projects':projects,'mode':'example' if modes=={True} else 'source','fields':FIELDS}
