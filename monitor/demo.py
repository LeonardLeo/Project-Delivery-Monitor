"""Invented reports for offline interface and extraction tests."""
from .core import connect,ingest,export
from pathlib import Path
import json

def populate(db):
    projects=[('DEMO-001','Community health services','2027-06-30','2027-12-31'),('DEMO-002','Primary school nutrition','2027-03-31','2027-03-31'),('DEMO-003','Rural water access','2028-01-31','2028-06-30')]
    for pid,title,old,new in projects:
        for i,(day,disclosed,closing,rating,risk) in enumerate([('2025-03-01','2025-03-08',old,'Satisfactory','Moderate'),('2025-09-01','2025-09-19',new,'Moderately Satisfactory','Substantial'),('2026-03-01','2026-03-22',new,'Moderately Satisfactory','Substantial')],1):
            pages=[f'Example implementation report {i}\nCurrent Closing Date: {closing}\nProgress towards achievement of PDO: Satisfactory\nOverall Implementation Progress (IP): {rating}\nOverall Risk Rating: {risk}', 'Example narrative. This fixture does not describe an actual project.']
            meta={'id':f'{pid}-R{i}','project':pid,'project_title':title,'title':f'Implementation report {i}','doc_date':day,'disclosed':disclosed,'url':''}
            ingest(db,meta,pages,json.dumps(pages).encode())

def render(db,path):
    template=Path(__file__).resolve().parents[1]/'web/workspace.html'
    payload=json.dumps(export(db),ensure_ascii=False).replace('<','\\u003c')
    Path(path).parent.mkdir(parents=True,exist_ok=True);Path(path).write_text(template.read_text().replace('__PAYLOAD__',payload))
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--db',default=':memory:');p.add_argument('--out',default='demo/index.html');p.add_argument('--real',action='store_true');a=p.parse_args()
    with connect(a.db) as db:
        if not a.real:populate(db)
        render(db,a.out)
