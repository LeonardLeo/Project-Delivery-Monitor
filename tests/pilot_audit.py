"""Validate imported evidence against stored page text and a visually reviewed source."""
import json
from collections import Counter
from pathlib import Path
from monitor.core import connect,export,history,compare

def main():
    with connect('delivery.sqlite') as db:
        corpus=export(db);summary={'projects':[],'source_evidence_checks':0}
        for project in corpus['projects']:
            reports=project['reports'];counts=Counter();available=0
            for report in reports:
                available+=report['disclosed'] is not None
                for field,f in report['fields'].items():
                    counts[field+':'+f['status']]+=1
                    for ev in f['evidence']:
                        pages=[]
                        for table in ('page','layout_page'):
                            r=db.execute('SELECT text FROM '+table+' WHERE report_id=? AND number=?',(report['id'],ev['page'])).fetchone()
                            if r:pages.append(r[0])
                        assert any(all(piece.strip() in p for piece in ev['quote'].splitlines()) for p in pages),(report['id'],field,ev)
                        summary['source_evidence_checks']+=1
                if report['disclosed']:
                    assert report['id'] in {x['id'] for x in history(db,project['id'],report['disclosed'])}
            assert available>=2,project['id']
            summary['projects'].append({'id':project['id'],'reports':len(reports),'available':available,'fields':dict(counts)})
        # One independently inspected source page (7 Aug 2025, Niger ISR sequence 10).
        n=next(r for p in corpus['projects'] for r in p['reports'] if r['id']=='D40036776')
        assert n['fingerprint']=='3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626'
        expected={'objective_rating':('Satisfactory',1),'implementation_rating':('Satisfactory',1),'risk_rating':('Substantial',1),'closing_date':('2026-12-31',10)}
        for field,(value,page) in expected.items():
            assert n['fields'][field]['value']==value,(field,n['fields'][field])
            assert any(e['page']==page for e in n['fields'][field]['evidence'])
        summary['visually_reviewed_reference']={'id':n['id'],'fields':len(expected),'status':'passed'}
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/pilot-validation.json').write_text(json.dumps(summary,indent=2))
        print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
