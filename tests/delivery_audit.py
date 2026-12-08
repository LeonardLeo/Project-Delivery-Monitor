"""Verify structured data against independently inspected source pages."""
import json
from pathlib import Path
from decimal import Decimal
from monitor.core import connect
from monitor.delivery import analysis
def main():
    with connect('delivery.sqlite') as db:
        result=analysis(db,'2026-12-08');checks=0
        for p in result['projects']:
            for r in p['reports']:
                for group in r['loans']+r['indicators']:
                    for ev in group['evidence']:
                        source=db.execute('SELECT text FROM layout_page WHERE report_id=? AND number=?',(r['id'],ev['page'])).fetchone()[0]
                        assert all(piece.strip() in source for piece in ev['quote'].splitlines())
                        checks+=1
        n=next(r for p in result['projects'] for r in p['reports'] if r['id']=='D40036776')
        assert n['sha256']=='3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626'
        loans={r['key']:r for r in n['loans']}
        expected={'IDA-69840':('50.00','49.31','0.00','28.33','19.37','59.39'),'IDA-D9040':('50.00','47.56','0.00','41.75','5.42','88.50'),'TF-B6336':('25.00','25.00','0.00','3.46','21.54','13.84')}
        for k,v in expected.items():
            r=loans[k];assert r['status']=='resolved'
            assert tuple(Decimal(r['value'][f]) for f in ('original','revised','cancelled','disbursed','undisbursed','published_percent'))==tuple(map(Decimal,v))
            assert any(e['page']==9 for e in r['evidence'])
        reference=[r for r in n['indicators'] if 'essential health, nutrition' in r['key'][1] and 'population' in r['key'][1]]
        assert len(reference)==1,[(r['key'],r['value']) for r in n['indicators']]
        r=reference[0];assert r['status']=='resolved'
        assert tuple(Decimal(r['value'][f]) for f in ('baseline','previous','current','target'))==tuple(map(Decimal,('0','1733253','2433714','6418251')))
        assert r['value']['current_date']=='2025-06-30' and r['value']['target_date']=='2026-06'
        assert any(e['page']==4 for e in r['evidence'])
        p=next(p for p in result['projects'] if p['id']=='P171767')
        assert any(t['days']==184 and t['later']['doc_date']=='2025-08-07' for t in p['milestones']['transitions'])
        old=next(r for p in result['projects'] for r in p['reports'] if r['id']=='D32202799')
        assert old['sha256']=='46321033456e0ff11df2f5122c5cadd100688fb1e54def5d8a50ef8bf156b363'
        # Record coverage of the older verified example separately; unsupported rows are not silently accepted.
        old_loans=[r for r in old['loans'] if r['key']=='IDA-65390' and r['status']=='resolved']
        old_indicators=[r for r in old['indicators'] if 'long-lasting insecticide nets' in r['key'][1] and 'girls' not in r['key'][1] and r['status']=='resolved']
        assert len(old_loans)==1, 'Legacy reference loan missing or ambiguous'
        assert len(old_indicators)==1, 'Legacy reference indicator missing or ambiguous'
        if old_loans:
            assert Decimal(old_loans[0]['value']['original'])==650 and Decimal(old_loans[0]['value']['undisbursed'])==Decimal('640.10')
            assert old_loans[0]['value']['amount_unit'].startswith('USD')
        if old_indicators:
            assert Decimal(old_indicators[0]['value']['current'])==Decimal('28.50') and old_indicators[0]['value']['previous'] is None
        if not old_loans or not old_indicators:
            # Limited exact layout diagnostics for the known reference pages.
            for table,page,marker in [('layout_page',8,'Disbursements (by loan)'),('page',8,'Disbursements (by loan)'),('layout_page',3,'End Target'),('page',3,'End Target')]:
                text=db.execute('SELECT text FROM '+table+' WHERE report_id=? AND number=?',(old['id'],page)).fetchone()[0]
                lines=text.splitlines();positions=[i for i,line in enumerate(lines) if marker.casefold() in line.casefold()]
                if positions:
                    i=positions[0];print('Legacy layout diagnostic',table,page,repr(lines[max(0,i-4):i+7]))
                else:print('Legacy layout diagnostic: heading absent',table,page)
        summary={'legacy_reference_loan_found':bool(old_loans),'legacy_reference_indicator_found':bool(old_indicators),'source_row_checks':checks,'visual_reference_loan_rows':3,'visual_reference_indicator_rows':1,'visual_reference_milestone_change_days':184}
        Path('artifacts/delivery-validation.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()
