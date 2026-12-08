"""Independent cross-artifact reconciliation of longitudinal comparisons."""
import json
from decimal import Decimal
from pathlib import Path
def main():
    root=Path('artifacts')
    delivery=json.loads((root/'delivery-analysis.json').read_text())
    data=json.loads((root/'longitudinal.json').read_text())
    assert delivery['cutoff']==data['cutoff']
    reports={r['id']:r for p in delivery['projects'] for r in p['reports']}
    seen=set();sources=0;deltas=0
    for r in data['records']:
        assert r['review_id'] not in seen
        seen.add(r['review_id'])
        assert r['earlier_date']<r['later_date']
        assert r['status']!='not comparable' or r['priority']=='coverage'
        for side in ('earlier','later'):
            state=r[side]
            if state is None:continue
            for s in state['sources']:
                p=reports[s['id']]
                assert p['sha256']==s['sha256'] and p['project']==r['project']
                assert p['doc_date']==r[side+'_date'] and p['disclosed']<=data['cutoff']
                assert any(g['evidence']==s['evidence'] for g in p[r['kind']])
                sources+=1
        for f in r['fields']:
            assert f['earlier']==r['earlier']['value'][f['field']]
            assert f['later']==r['later']['value'][f['field']]
            if f['delta'] is not None:
                assert Decimal(f['later'])-Decimal(f['earlier'])==Decimal(f['delta'])
                deltas+=1
    result={'candidates':len(seen),'source_references':sources,'numeric_differences':deltas,'status':'passed','scope':'Cross-artifact arithmetic and provenance consistency, not independent extraction accuracy.'}
    (root/'longitudinal-validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
