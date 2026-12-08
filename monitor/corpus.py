"""Inventory publication variants without silently collapsing different reports."""
import argparse,json
from collections import defaultdict,Counter
from pathlib import Path
from contextlib import closing
from .core import connect,export

def audit(db):
    projects=[];counts=Counter()
    for p in export(db)['projects']:
        reports=p['reports'];by_date=defaultdict(list);by_hash=defaultdict(list)
        for r in reports:
            by_date[r['doc_date']].append(r)
            by_hash[r['fingerprint']].append(r)
            counts['reports']+=1
            counts['available']+=bool(r['disclosed'])
            counts['pages']+=r['page_count']
            for field,x in r['fields'].items():counts[field+':'+x['status']]+=1
        def item(r):
            return {'id':r['id'],'date':r['doc_date'],'disclosed':r['disclosed'],
                    'language':r['metadata'].get('language'),'report_number':r['metadata'].get('report_number'),
                    'sha256':r['fingerprint'],'url':r['url']}
        variants=[{'date':day,'reports':[item(r) for r in rows],
                   'distinct_pdf_hashes':len({r['fingerprint'] for r in rows})}
                  for day,rows in sorted(by_date.items()) if len(rows)>1]
        repeats=[{'sha256':sha,'reports':[item(r) for r in rows]} for sha,rows in by_hash.items() if len(rows)>1]
        projects.append({'id':p['id'],'reports':len(reports),'available':sum(bool(r['disclosed']) for r in reports),
                         'same_date_groups':variants,'identical_pdf_groups':repeats})
    return {'counts':dict(counts),'projects':projects,
            'policy':'Same-date records are publication variants, not chronological changes. Identical PDF bytes are flagged, not deleted. Language and report number are publisher metadata, not inferred translation equivalence.'}

def diagnostics(db):
    # Bounded layout clues, not a public copy of the source corpus.
    output=[]
    for p in export(db)['projects']:
        for r in p['reports']:
            unresolved=[k for k,v in r['fields'].items() if v['status']!='resolved']
            if not unresolved:continue
            clues=[]
            for page,text in db.execute('SELECT number,text FROM layout_page WHERE report_id=? ORDER BY number',(r['id'],)):
                lines=text.splitlines()
                for i,line in enumerate(lines):
                    if any(x in line.casefold() for x in ('overall ratings','overall risk rating','operation closing','current closing','revised closing','key dates','closing date','risque global','date de clôture')):
                        clues.append({'page':page,'lines':[s.strip()[:240] for s in lines[max(0,i-1):i+3]]})
                        if len(clues)>=12:break
                if len(clues)>=12:break
            output.append({'id':r['id'],'project':p['id'],'language':r['metadata'].get('language'),'unresolved':unresolved,'clues':clues})
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--output',default='artifacts/corpus-audit.json');a=p.parse_args()
    with closing(connect(a.db)) as db:
        result=audit(db);clues=diagnostics(db)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    out.with_name('layout-diagnostics.json').write_text(json.dumps(clues,indent=2,ensure_ascii=False))
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
