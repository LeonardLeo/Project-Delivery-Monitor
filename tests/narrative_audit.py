"""Verify source segments and one visually inspected report boundary."""
import json
from pathlib import Path
from monitor.core import connect
def main():
    data=json.loads(Path('artifacts/narrative.json').read_text());checks=0
    with connect('delivery.sqlite') as db:
        for p in data['projects']:
            for r in p['reports']:
                assert r['disclosed']<=data['cutoff']
                for section in r['sections']:
                    page=db.execute('SELECT text FROM page WHERE report_id=? AND number=?',(r['id'],section['page'])).fetchone()[0]
                    assert section['heading'] in page and section['boundary'] in page
                    assert all(line in page for line in section['lines'])
                    checks+=1
        ref=next(r for p in data['projects'] for r in p['reports'] if r['id']=='D40036776')
        assert ref['sha256']=='3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626'
        assert ref['status']=='resolved',ref['status']
        section=ref['sections'][0]
        assert section['page']==2 and '4.2' in section['boundary']
        assert 'closing date by six months' in section['text']
        assert 'Original MPA Program Development Objective' not in section['text']
    result={'source_sections_checked':checks,'visual_reference_page':2,'status':'passed'}
    Path('artifacts/narrative-validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
