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
def boilerplate(line,project=None,title=None):
    if HEADER.fullmatch(line) or re.fullmatch(r'(?:\d{1,2}/\d{1,2}/\d{4}\s+)?Page\s+\d+\s+of\s+\d+',line,re.I) or line.casefold()=='for official use only':
        return True
    # Exact project title with its identifier, allowing the publisher's
    # optional colon after the country. Do not strip arbitrary project mentions.
    if project and title and line.endswith('('+project+')'):
        actual=line[:-(len(project)+2)].strip()
        canonical=lambda x:clean(x.replace(':','')).casefold()
        return canonical(actual)==canonical(title)
    return False

def extract(pages,project=None,title=None):
    # An exact heading and explicit closing boundary are mandatory. Accept
    # at most two page breaks, never skip blank pages or unknown numbered sections.
    all_lines=[text.splitlines() for text in pages]
    starts=[(p,i) for p,lines in enumerate(all_lines) for i,line in enumerate(lines) if START.fullmatch(clean(line))]
    if len(starts)!=1:return {'status':'ambiguous' if starts else 'unsupported','sections':[]}
    start_page,start=starts[0];heading=all_lines[start_page][start].strip()
    fragments=[];boundary=None;boundary_page=None
    for p in range(start_page,min(len(all_lines),start_page+3)):
        lines=all_lines[p]
        if p>start_page and not any(clean(x) and not boilerplate(clean(x),project,title) for x in lines):
            return {'status':'unsupported','sections':[]}
        rows=[]
        for raw in lines[start+1 if p==start_page else 0:]:
            line=clean(raw)
            if not line or boilerplate(line,project,title):continue
            if STOP.match(line):
                boundary=raw.strip();boundary_page=p+1;break
            if re.match(r'^\d+(?:\.\d+)*\.\s+[A-Z]',line) or START.fullmatch(line):
                return {'status':'unsupported','sections':[]}
            rows.append(raw.strip())
        if rows:fragments.append({'page':p+1,'lines':rows})
        if boundary is not None:break
    rows=[line for fragment in fragments for line in fragment['lines']]
    text=clean(' '.join(rows))
    if boundary is None or len(text)<40:return {'status':'unsupported','sections':[]}
    return {'status':'resolved','sections':[{'page':start_page+1,'boundary_page':boundary_page,
        'heading':heading,'boundary':boundary,'lines':rows,'fragments':fragments,'text':text}]}

def sentences(text):
    # Punctuation boundaries only; these are text segments, not semantic claims.
    return [s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])',text) if s]

def wording_marks(earlier,later):
    """Literal token differences; preserve exact characters on both sides."""
    left=re.findall(r'\s+|\w+|[^\w\s]',earlier)
    right=re.findall(r'\s+|\w+|[^\w\s]',later)
    marks={'earlier':[],'later':[]}
    if len(left)+len(right)>6000:
        return {'earlier':[{'text':earlier,'changed':True}],'later':[{'text':later,'changed':True}]}
    for op,i,j,k,l in SequenceMatcher(None,left,right,autojunk=False).get_opcodes():
        for side,tokens in [('earlier',left[i:j]),('later',right[k:l])]:
            if tokens:marks[side].append({'text':''.join(tokens),'changed':op!='equal'})
    return marks

def compare(a,b):
    if a['status']!='resolved' or b['status']!='resolved':return {'status':'not comparable','changes':[]}
    x=a['sections'][0]['text'];y=b['sections'][0]['text']
    left,right=sentences(x),sentences(y)
    matcher=SequenceMatcher(None,left,right,autojunk=False)
    edits=[]
    for op,i,j,k,l in matcher.get_opcodes():
        if op!='equal':
            edits.append({'operation':op,'earlier':left[i:j],'later':right[k:l],
                          'marks':wording_marks(' '.join(left[i:j]),' '.join(right[k:l]))})
    return {'status':'changed wording' if edits else 'unchanged wording','changes':edits}

def report_source(db,r,title):
    pages=[row[0] for row in db.execute('SELECT text FROM page WHERE report_id=? ORDER BY number',(r['id'],))]
    return {'id':r['id'],'doc_date':r['doc_date'],'disclosed':r['disclosed'],'url':r['url'],'sha256':r['fingerprint'],**extract(pages,r['project'],title)}

def run(db,cutoff,project=None):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    results=[]
    for p in export(db)['projects']:
        if project and p['id']!=project:continue
        reports=[report_source(db,r,p['title']) for r in p['reports'] if r['disclosed'] and r['disclosed']<=cutoff]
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
    return {'cutoff':cutoff,'projects':results,'limitations':'Explicitly bounded English implementation-status sections spanning up to three contiguous pages. Differences are literal wording edits, not inferred events, omissions, sentiment or project performance.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--cutoff',default='2026-12-08');p.add_argument('--output',default='artifacts/narrative.json');a=p.parse_args()
    with closing(connect(a.db)) as db:r=run(db,a.cutoff)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps({'narrative_reports':dict(Counter(x['status'] for p in r['projects'] for x in p['reports'])),'narrative_comparisons':dict(Counter(x['status'] for p in r['projects'] for x in p['comparisons']))},indent=2))
if __name__=='__main__':main()
