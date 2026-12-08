"""Verify source segments and one visually inspected report boundary."""
import json,re
from pathlib import Path
from monitor.core import connect
def main():
    data=json.loads(Path('artifacts/narrative.json').read_text());checks=0;fragments=0;multi=0;edits=0
    with connect('delivery.sqlite') as db:
        for p in data['projects']:
            for r in p['reports']:
                assert r['disclosed']<=data['cutoff']
                for section in r['sections']:
                    page=db.execute('SELECT text FROM page WHERE report_id=? AND number=?',(r['id'],section['page'])).fetchone()[0]
                    end=db.execute('SELECT text FROM page WHERE report_id=? AND number=?',(r['id'],section['boundary_page'])).fetchone()[0]
                    assert section['heading'] in page and section['boundary'] in end
                    assert 0<=section['boundary_page']-section['page']<=2
                    assert section['lines']==[line for f in section['fragments'] for line in f['lines']]
                    for f in section['fragments']:
                        original=db.execute('SELECT text FROM page WHERE report_id=? AND number=?',(r['id'],f['page'])).fetchone()[0]
                        assert all(line in original for line in f['lines'])
                        fragments+=1
                    multi+=section['boundary_page']>section['page']
                    assert not any(re.fullmatch(r'(?:\d{1,2}/\d{1,2}/\d{4}\s+)?Page\s+\d+\s+of\s+\d+',line,re.I) or line.casefold()=='for official use only' for line in section['lines'])
                    checks+=1
            for pair in p['comparisons']:
                for change in pair['changes']:
                    for side in ('earlier','later'):
                        assert ''.join(x['text'] for x in change['marks'][side])==' '.join(change[side])
                    edits+=1
        ref=next(r for p in data['projects'] for r in p['reports'] if r['id']=='D40036776')
        assert ref['sha256']=='3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626'
        assert ref['status']=='resolved',ref['status']
        section=ref['sections'][0]
        assert section['page']==2 and '4.2' in section['boundary']
        assert 'closing date by six months' in section['text']
        assert 'Original MPA Program Development Objective' not in section['text']
    result={'source_sections_checked':checks,'source_fragments_checked':fragments,'multi_page_sections':multi,'wording_edits_reconstructed':edits,'visual_reference_page':2,'status':'passed'}
    Path('artifacts/narrative-validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
