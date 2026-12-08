"""Compare explicitly bounded implementation-status prose, with page provenance."""
import argparse,json,re
from collections import Counter,defaultdict
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path
from .core import connect,export,iso

START=re.compile(r'^(?:4\.1\s+)?Implementation Status and Key Decisions\s*$',re.I)
STOP=re.compile(r'^(?:4\.[2-9]\s+|5\.\s+|Risks\s*$|Systematic Operations Risk.Rating Tool\s*$|Results\s*$|Overall Ratings\s*$|MPA Program Development Objective\s*$|Multiphase Programmatic Approach.*Status)',re.I)
HEADER=re.compile(r'^(?:The World Bank(?: Implementation Status & Results Report)?|Implementation Status & Results Report|Public Disclosure Authorized(?:\s+Public Disclosure Authorized)*|(?:[A-Za-z]{3}\s+\d{1,2},\s+\d{4}\s+)?Page\s+\d+\s+of\s+\d+)$',re.I)

def clean(text):return ' '.join(text.split())
def extract(pages):
    # Conservative: one explicit start and stop, within a single source page.
    # Cross-page narratives remain unsupported rather than absorbing page headers.
    sections=[]
    for page,text in enumerate(pages,1):
        lines=text.splitlines()
        for start,line in enumerate(lines):
            if not START.fullmatch(clean(line)):continue
            end=next((i for i in range(start+1,len(lines)) if STOP.match(clean(lines[i]))),None)
            if end is None:continue
            rows=[r.strip() for r in lines[start+1:end] if r.strip() and not HEADER.fullmatch(clean(r))]
            if rows and len(clean(' '.join(rows)))>=40:
                sections.append({'page':page,'heading':line.strip(),'boundary':lines[end].strip(),'lines':rows,'text':clean(' '.join(rows))})
    if len(sections)!=1:return {'status':'ambiguous' if sections else 'unsupported','sections':sections}
    return {'status':'resolved','sections':sections}

def sentences(text):
    # Punctuation boundaries only; these are text segments, not semantic claims.
    return [s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])',text) if s]

def compare(a,b):
    if a['status']!='resolved' or b['status']!='resolved':return {'status':'not comparable','changes':[]}
    x=a['sections'][0]['text'];y=b['sections'][0]['text']
    left,right=sentences(x),sentences(y)
    matcher=SequenceMatcher(None,left,right,autojunk=False)
    edits=[]
    for op,i,j,k,l in matcher.get_opcodes():
        if op!='equal':edits.append({'operation':op,'earlier':left[i:j],'later':right[k:l]})
    return {'status':'changed wording' if edits else 'unchanged wording','changes':edits}

def report_source(db,r):
    pages=[row[0] for row in db.execute('SELECT text FROM page WHERE report_id=? ORDER BY number',(r['id'],))]
    return {'id':r['id'],'doc_date':r['doc_date'],'disclosed':r['disclosed'],'url':r['url'],'sha256':r['fingerprint'],**extract(pages)}

def run(db,cutoff,project=None):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    results=[]
    for p in export(db)['projects']:
        if project and p['id']!=project:continue
        reports=[report_source(db,r) for r in p['reports'] if r['disclosed'] and r['disclosed']<=cutoff]
        groups=defaultdict(list)
        for r in reports:groups[r['doc_date']].append(r)
        def consensus(day):
            rows=groups[day]
            if not all(r['status']=='resolved' for r in rows) or len({r['sections'][0]['text'] for r in rows})!=1:
                return {'status':'unsupported or conflicting variants','sections':[]}
            return rows[0]
        comparisons=[]
        for a,b in zip(sorted(groups),sorted(groups)[1:]):
            comparisons.append({'earlier_date':a,'later_date':b,'earlier_sources':groups[a],'later_sources':groups[b],**compare(consensus(a),consensus(b))})
        results.append({'project':p['id'],'reports':reports,'comparisons':comparisons})
    return {'cutoff':cutoff,'projects':results,'limitations':'Single-page explicitly bounded English implementation-status sections only. Differences are literal wording edits, not inferred events, omissions, sentiment or project performance.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--cutoff',default='2026-12-08');p.add_argument('--output',default='artifacts/narrative.json');a=p.parse_args()
    with closing(connect(a.db)) as db:r=run(db,a.cutoff)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps({'narrative_reports':dict(Counter(x['status'] for p in r['projects'] for x in p['reports'])),'narrative_comparisons':dict(Counter(x['status'] for p in r['projects'] for x in p['comparisons']))},indent=2))
if __name__=='__main__':main()
