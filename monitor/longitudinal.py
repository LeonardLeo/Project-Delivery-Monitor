"""Conservative report-date comparisons and auditable review candidates."""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter,defaultdict
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from .core import connect,iso
from .delivery import analysis

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))

def normalize_name(name):
    # Only known decorative leading glyphs and whitespace; no token deletion,
    # stemming, punctuation removal, or inferred equivalence.
    name=unicodedata.normalize('NFC',name).casefold()
    return ' '.join(name.lstrip(' \u25ba\u25b6\u25cf\u2022\uf06c\uf079\u25a0').split())

def identity(group,kind):
    if kind=='loans':return ('loan',group['key'])
    evidence=group['evidence']
    codes={r.get('source_indicator_id') for r in evidence if r.get('source_indicator_id')}
    # Do not resolve disagreement in published identifier.
    if len(codes)>1:return None
    section,name,unit=group['key']
    return ('indicator-name',section,normalize_name(name),unit)

def numeric_equal(x,y):
    if x is None or y is None:return x is y
    return Decimal(x)==Decimal(y)

def source(report,group):
    return {'id':report['id'],'sha256':report['sha256'],'disclosed':report['disclosed'],
            'doc_date':report['doc_date'],'url':report['url'],'evidence':group['evidence']}

def date_state(reports,kind):
    # A missing row in one variant is not evidence that it was removed.
    maps=[]
    for report in reports:
        grouped=defaultdict(list)
        for group in report[kind]:
            key=identity(group,kind)
            if key:grouped[key].append(group)
        maps.append((report,grouped))
    keys=set().union(*(set(m) for _,m in maps))
    out={}
    for key in keys:
        pairs=[(report,g) for report,m in maps for g in m.get(key,[])]
        complete=all(len(m.get(key,[]))==1 for _,m in maps)
        values=[g['value'] for _,g in pairs]
        # Decimal formatting changes are not numerical changes.
        nums=('original','revised','cancelled','disbursed','undisbursed','published_percent') if kind=='loans' else ('baseline','previous','current','target')
        def normalize(v):
            return {k:(str(Decimal(x).normalize()) if k in nums and x is not None else x) for k,x in v.items()}
        resolved=complete and all(g['status']=='resolved' and g['value'] is not None for _,g in pairs)
        if resolved:resolved=len({canonical(normalize(v)) for v in values})==1
        first=pairs[0][1]
        out[key]={'value':values[0] if resolved else None,'status':'resolved' if resolved else 'unresolved',
                  'label':first['key'] if kind=='loans' else first['evidence'][0]['name'],
                  'sources':[source(r,g) for r,g in pairs]}
    return out

def changes(a,b,kind):
    if a is None or b is None:return 'not comparable',[],['row absent or unsupported in one report date']
    if a['status']!='resolved' or b['status']!='resolved':return 'unresolved',[],['publication variants or candidates disagree']
    old,new=a['value'],b['value']
    if kind=='loans' and old['amount_unit']!=new['amount_unit']:
        return 'not comparable',[],['reported currency or amount unit differs']
    numeric=('original','revised','cancelled','disbursed','undisbursed','published_percent') if kind=='loans' else ('baseline','previous','current','target')
    fields=[]
    for key in numeric:
        x,y=old[key],new[key]
        if numeric_equal(x,y):continue
        fields.append({'field':key,'earlier':x,'later':y,'delta':str(Decimal(y)-Decimal(x)) if x is not None and y is not None else None})
    for key in (('loan_status',) if kind=='loans' else ('baseline_date','previous_date','current_date','target_date')):
        if old[key]!=new[key]:fields.append({'field':key,'earlier':old[key],'later':new[key],'delta':None})
    flags=[]
    if kind=='indicators':
        if old['baseline'] is not None and new['baseline'] is not None and not numeric_equal(old['baseline'],new['baseline']):
            flags.append('reported baseline changed')
        if old['current_date'] and old['current_date']==new['previous_date'] and old['current'] is not None and new['previous'] is not None and not numeric_equal(old['current'],new['previous']):
            flags.append('previous value differs from earlier current value')
        if old['current_date'] and old['current_date']==new['current_date'] and not numeric_equal(old['current'],new['current']):
            flags.append('same observation date, revised value')
        if old['current_date'] and new['current_date'] and old['current_date']>new['current_date']:
            flags.append('current observation date moved backwards')
        if any(f['field'] in ('target','target_date') for f in fields):flags.append('reported target changed')
        if any(e.get('quality_flags') for s in b['sources'] for e in s['evidence']):
            flags.append('source row has a quality flag')
    else:
        if Decimal(new['published_percent'])<Decimal(old['published_percent']):flags.append('published disbursement percentage decreased')
        if not 0<=Decimal(new['published_percent'])<=100:flags.append('published percentage outside 0–100')
    return ('changed' if fields else 'unchanged'),fields,flags

def build(project,cutoff):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Cutoff required')
    dates=defaultdict(list)
    for r in project['reports']:
        if r['disclosed'] and r['disclosed']<=cutoff:dates[r['doc_date']].append(r)
    timeline=sorted(dates)
    output=[]
    for kind in ('loans','indicators'):
        states={d:date_state(dates[d],kind) for d in timeline}
        for first,second in zip(timeline,timeline[1:]):
            a,b=states[first],states[second]
            for k in sorted(a.keys()|b.keys()):
                x,y=a.get(k),b.get(k)
                status,fields,flags=changes(x,y,kind)
                if status=='unchanged' and not flags:continue
                record={'project':project['id'],'kind':kind,'identity':k,'label':(y or x)['label'],
                        'earlier_date':first,'later_date':second,'status':status,'fields':fields,'flags':flags,
                        'earlier':x,'later':y}
                # Stable review key binds exact evidence and extracted values, not the viewing cutoff.
                if kind=='indicators' and x and y and x['status']==y['status']=='resolved':
                    old,new=x['value'],y['value']
                    same_date=bool(old['current_date'] and old['current_date']==new['previous_date'])
                    continuity='confirmed' if same_date and old['current'] is not None and new['previous'] is not None and numeric_equal(old['current'],new['previous']) else 'value differs' if same_date and old['current'] is not None and new['previous'] is not None else 'not established'
                    record['continuity']=continuity
                record['review_id']=hashlib.sha256(canonical(record).encode()).hexdigest()
                record['priority']='coverage' if status=='not comparable' else 'investigate' if flags or status=='unresolved' else 'review'
                output.append(record)
    return sorted(output,key=lambda r:({'investigate':0,'review':1,'coverage':2}[r['priority']],r['later_date'],r['kind'],r['label'],r['review_id']))

def run(db,cutoff):
    data=analysis(db,cutoff)
    rows=[r for p in data['projects'] for r in build(p,cutoff)]
    return {'cutoff':cutoff,'records':rows,'counts':dict(Counter(r['status'] for r in rows)),
            'priorities':dict(Counter(r['priority'] for r in rows)),
            'flags':dict(Counter(f for r in rows for f in r['flags'])),
            'continuity':dict(Counter(r.get('continuity','not applicable') for r in rows)),
            'method':'Adjacent eligible report dates, same-date consensus, exact normalised section/name/unit within project; published codes retained as provenance. No fuzzy name equivalence or removal claims. Unchanged unflagged rows omitted. Review priorities are rules, not probabilities.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='delivery.sqlite');p.add_argument('--cutoff',default='2026-12-08')
    p.add_argument('--output',default='artifacts/longitudinal.json');a=p.parse_args()
    with closing(connect(a.db)) as db:result=run(db,a.cutoff)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))
if __name__=='__main__':main()
