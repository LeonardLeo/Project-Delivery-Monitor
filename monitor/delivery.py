"""Conservative structured delivery analysis of immutable report pages."""
import argparse,json,re
from collections import Counter,defaultdict
from contextlib import closing
from datetime import date,datetime
from decimal import Decimal
from pathlib import Path
from .core import connect,export,iso

NUM=r'[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
DAY=r'\d{1,2}-[A-Za-z]{3}-\d{4}'
MONTH=r'[A-Za-z]{3}/\d{4}'
FIN_HEADER=re.compile(r'Loan/Credit/TF\s+Status\s+Original\s+Revised\s+Cancelled\s+Disbursed\s+Undisbursed\s+%\s*Disbursed',re.I)
FIN_ROW=re.compile(r'((?:IDA|IBRD|TF)-[A-Z0-9-]+)\s+([A-Za-z][A-Za-z /-]*?)\s+'+r'\s+'.join('('+NUM+')' for _ in range(6))+r'\s*%')
RESULT_HEADER=re.compile(r'Baseline\s+Actual\s*\(Previous\)\s+Actual\s*\(Current\)\s+Closing Period',re.I)
RESULT_ROW=re.compile(r'(?<!\S)('+NUM+r')\s+('+MONTH+r')\s+('+NUM+r')\s+('+DAY+r')\s+('+NUM+r')\s+('+DAY+r')\s+('+NUM+r')\s+('+MONTH+r')\s*$')
UNIT=re.compile(r'\((Number|Percentage)\)\s*$',re.I)
def clean(s):return ' '.join(s.split())
def number(s):return str(Decimal(s.replace(',','')))
def month(s):return datetime.strptime(s,'%b/%Y').strftime('%Y-%m')
def dates(a,b,c,d):return [month(a),iso(b),iso(c),month(d)]

def finance(pages):
    for page,text in enumerate(pages,1):
        active=False
        for raw in text.splitlines():
            line=clean(raw)
            if FIN_HEADER.fullmatch(line):active=True;continue
            if not active:continue
            if re.match(r'^\d+(?:\.\d+)*\.?\s+[A-Za-z]',line) or re.search(r'Key Dates \(by loan\)',line,re.I):active=False;continue
            m=FIN_ROW.fullmatch(line)
            if not m:continue
            vals=[number(v) for v in m.groups()[2:]]
            yield {'loan':m[1],'loan_status':m[2],**dict(zip(('original','revised','cancelled','disbursed','undisbursed','published_percent'),vals)),
                   'amount_unit':'as published; currency/scale not confirmed by table header','page':page,'quote':raw.strip()}

def indicators(pages):
    # Only numeric, fully dated rows from the explicit four-period table.
    # A same-page wrapped indicator label is accepted only if it ends in a known unit.
    active=False;section=None
    for page,text in enumerate(pages,1):
        lines=text.splitlines()
        for i,raw in enumerate(lines):
            line=clean(raw)
            if re.search(r'PDO Indicators by PDO Outcomes',line,re.I):section='PDO';active=False
            elif re.search(r'Intermediate Results Indicators by Components',line,re.I):section='Intermediate';active=False
            elif re.match(r'^\d+\.\s+(?:DATA ON FINANCIAL|KEY DATES|RESTRUCTURING)',line,re.I):section=None;active=False
            if RESULT_HEADER.search(line) and section:active=True;continue
            if not active or not section:continue
            m=RESULT_ROW.search(raw)
            if not m:continue
            prefix=raw[:m.start()].strip()
            if not prefix or not re.search(r'[A-Za-z]',prefix):continue
            parts=[prefix];evidence=[raw.strip()]
            if not UNIT.search(clean(prefix)):
                for following in lines[i+1:i+9]:
                    left=following[:m.start()].strip()
                    right=following[m.start():].strip()
                    if not left:break
                    if re.search(r'Comments on|achieving targets|Indicator Name',left,re.I):break
                    if RESULT_ROW.search(following):break
                    # A comments cell can appear to the right of the wrapped label.
                    if right and not re.match(r'Comments on|achieving targets',right,re.I):break
                    parts.append(left);evidence.append(following.strip())
                    if UNIT.search(clean(left)):break
            label=clean(' '.join(parts));u=UNIT.search(label)
            if not u:continue
            name=label[:u.start()].strip()
            if not name:continue
            try:
                vals=[number(m[j]) for j in (1,3,5,7)]
                ds=dates(*(m[j] for j in (2,4,6,8)))
            except ValueError:continue
            yield {'name':name,'unit':u[1].title(),'section':section,'baseline':vals[0],'previous':vals[1],
                   'current':vals[2],'target':vals[3],'baseline_date':ds[0],'previous_date':ds[1],
                   'current_date':ds[2],'target_date':ds[3],'page':page,'quote':'\n'.join(evidence),
                   'quality_flags':['percentage outside 0–100'] if u[1].casefold()=='percentage' and any(not 0<=Decimal(v)<=100 for v in vals) else []}

def group_rows(rows,key,values):
    groups=defaultdict(list)
    for row in rows:groups[key(row)].append(row)
    out=[]
    for k,group in groups.items():
        signatures={tuple(r[v] for v in values) for r in group}
        out.append({'key':k,'status':'resolved' if len(signatures)==1 else 'ambiguous',
                    'value':{v:group[0][v] for v in values} if len(signatures)==1 else None,
                    'evidence':group})
    return out

FIN_FIELDS=('loan_status','original','revised','cancelled','disbursed','undisbursed','published_percent','amount_unit')
IND_FIELDS=('baseline','previous','current','target','baseline_date','previous_date','current_date','target_date')
def details(db,report):
    layout=[r[0] for r in db.execute('SELECT text FROM layout_page WHERE report_id=? ORDER BY number',(report['id'],))]
    # Use layout text to retain exact source-row position.
    loans=group_rows(finance(layout),lambda r:r['loan'],FIN_FIELDS)
    results=group_rows(indicators(layout),lambda r:(r['section'],r['name'].casefold(),r['unit']),IND_FIELDS)
    return {'id':report['id'],'project':report['project'],'doc_date':report['doc_date'],'disclosed':report['disclosed'],
            'sha256':report['fingerprint'],'url':report['url'],'loans':loans,'indicators':results}

def milestones(reports,cutoff):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    eligible=[r for r in reports if r['disclosed'] and r['disclosed']<=cutoff]
    by_date=defaultdict(list)
    for r in eligible:by_date[r['doc_date']].append(r)
    timeline=[]
    for day,rows in sorted(by_date.items()):
        vals=[r['fields']['closing_date'] for r in rows]
        unique={v['value'] for v in vals if v['status']=='resolved'}
        closing=next(iter(unique)) if len(unique)==1 and all(v['status']=='resolved' for v in vals) else None
        timeline.append({'doc_date':day,'closing_date':closing,'status':'resolved' if closing else 'unresolved',
                         'reports':[{'id':r['id'],'sha256':r['fingerprint'],'disclosed':r['disclosed'],'url':r['url'],
                                     'evidence':r['fields']['closing_date']['evidence']} for r in rows]})
    transitions=[]
    for a,b in zip(timeline,timeline[1:]):
        delta=(date.fromisoformat(b['closing_date'])-date.fromisoformat(a['closing_date'])).days if a['closing_date'] and b['closing_date'] else None
        transitions.append({'earlier':a,'later':b,'days':delta,'status':'unresolved' if delta is None else 'extended' if delta>0 else 'shortened' if delta<0 else 'unchanged'})
    net=None
    if timeline and timeline[0]['closing_date'] and timeline[-1]['closing_date']:
        net=(date.fromisoformat(timeline[-1]['closing_date'])-date.fromisoformat(timeline[0]['closing_date'])).days
    return {'available_reports':len(eligible),'distinct_dates':len(timeline),'timeline':timeline,'transitions':transitions,
            'net_days':net,'latest':timeline[-1] if timeline else None}

def analysis(db,cutoff):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    result=[]
    for p in export(db)['projects']:
        eligible=[r for r in p['reports'] if r['disclosed'] and r['disclosed']<=cutoff]
        result.append({'id':p['id'],'title':p['title'],'milestones':milestones(p['reports'],cutoff),
                       'reports':[details(db,r) for r in eligible]})
    return {'cutoff':cutoff,'projects':result,'limitations':'Net change uses earliest and latest available planned dates, not original schedule or actual delay. Same-date variants require agreement. Financial rows preserve printed values; no cross-loan totals or inferred currency. Results cover only supported numeric dated rows; no inferred achievement direction.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--cutoff',default='2026-12-08');p.add_argument('--output',default='artifacts/delivery-analysis.json');a=p.parse_args()
    with closing(connect(a.db)) as db:result=analysis(db,a.cutoff)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2,ensure_ascii=False))
    summary=[]
    for p in result['projects']:
        m=p['milestones'];summary.append({'project':p['id'],'available':m['available_reports'],'dates':m['distinct_dates'],'net_days':m['net_days'],
          'transitions':dict(Counter(t['status'] for t in m['transitions'])),
          'loan_rows':sum(len(r['loans']) for r in p['reports']),'indicator_rows':sum(len(r['indicators']) for r in p['reports']),
          'reports_with_loans':sum(bool(r['loans']) for r in p['reports']),'reports_with_indicators':sum(bool(r['indicators']) for r in p['reports'])})
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
