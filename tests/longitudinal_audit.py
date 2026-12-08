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
    # Independent visual reference: page 3 of two Nigerian ISR publications.
    case=[r for r in data['records'] if r['project']=='P167156' and r.get('continuity')=='value differs' and r['earlier_date']=='2022-09-29' and r['later_date']=='2023-12-21' and 'long-lasting insecticide nets' in r['label'].casefold()]
    assert len(case)==1
    r=case[0]
    assert r['earlier']['value']['current_date']==r['later']['value']['current_date']=='2022-08-08'
    assert Decimal(r['earlier']['value']['current'])==Decimal('41.20')
    assert Decimal(r['later']['value']['current'])==Decimal('28.50')
    assert Decimal(r['later']['value']['previous'])==Decimal('28.50')
    assert 'same observation date, revised value' in r['flags']
    assert r['earlier']['sources'][0]['sha256']=='a6da8e2cd1e00a8390b2b8f5e480f7bd45e0c156e96701d955982793d7a1101b'
    assert r['later']['sources'][0]['sha256']=='899fccc344b914f388da9c7d5d7ffbf04c0936424494bea1e155d0b4ab591a39'
    assert any(e['page']==3 for e in r['earlier']['sources'][0]['evidence'])
    assert any(e['page']==3 for e in r['later']['sources'][0]['evidence'])
    result={'visual_reference_pairs':1,'candidates':len(seen),'source_references':sources,'numeric_differences':deltas,'status':'passed','scope':'Cross-artifact arithmetic and provenance consistency, not independent extraction accuracy.'}
    (root/'longitudinal-validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
