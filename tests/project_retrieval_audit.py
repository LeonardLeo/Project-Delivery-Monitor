"""Project-wide retrieval against previously visually checked, fingerprinted references."""
import json,time
from pathlib import Path
from contextlib import closing
from monitor.core import connect
from monitor.retrieval import Search,pages,METHODS,metrics

# These references were inspected during the extraction and longitudinal audits.
# The task specifies a publication or a reported value; these are target-page
# references, not exhaustive relevance assessments of every page in the corpus.
REFERENCES=[
 ('P171767','2025-08-07','D40036776',9,'3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626','August 2025 Niger financing IDA-69840 disbursement 59.39 percent'),
 ('P171767','2025-08-07','D40036776',4,'3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626','August 2025 essential health nutrition population services 2433714 recipients target'),
 ('P171767','2025-08-07','D40036776',10,'3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626','August 2025 planned operation closing cancellation 31-Dec-2026'),
 ('P171767','2025-08-07','D40036776',2,'3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626','implementation status extension closing date by six months August 2025'),
 ('P167156','2020-06-30','D32202799',8,'46321033456e0ff11df2f5122c5cadd100688fb1e54def5d8a50ef8bf156b363','June 2020 Nigeria IDA-65390 USD undisbursed 640.10'),
 ('P167156','2020-06-30','D32202799',3,'46321033456e0ff11df2f5122c5cadd100688fb1e54def5d8a50ef8bf156b363','June 2020 children sleeping under long-lasting insecticide nets 28.50'),
 ('P167156','2022-09-29','D33908434',3,'a6da8e2cd1e00a8390b2b8f5e480f7bd45e0c156e96701d955982793d7a1101b','September 2022 children under five sleeping under insecticide nets 41.20'),
 ('P167156','2023-12-21','D34222368',3,'899fccc344b914f388da9c7d5d7ffbf04c0936424494bea1e155d0b4ab591a39','December 2023 long-lasting insecticide nets proxy survey 28.50'),
]
def main():
    cases=[];indexes={}
    with closing(connect('delivery.sqlite')) as db:
        for project,cutoff,report,page,sha,query in REFERENCES:
            key=(project,cutoff)
            if key not in indexes:indexes[key]=Search(pages(db,project,cutoff))
            search=indexes[key];target=report+':'+str(page)
            assert search.docs[target]['metadata']['sha256']==sha
            assert all(d['metadata']['project']==project and d['metadata']['disclosed']<=cutoff for d in search.docs.values())
            case={'project':project,'cutoff':cutoff,'query':query,'target_page':target,'sha256':sha,
                  'pages_searched':len(search.docs),'reports_searched':len({d['metadata']['report_id'] for d in search.docs.values()}),'methods':{}}
            for method in METHODS:
                start=time.perf_counter();hits=search.search(query,method)
                elapsed=time.perf_counter()-start
                for h in hits:
                    doc=search.docs[h['page_id']]
                    assert doc['text'][h['start_char']:h['end_char']]==h['text']
                    assert h['disclosed']<=cutoff and h['project']==project
                case['methods'][method]={'metrics':metrics(hits,{target}),'seconds':elapsed,
                    'pages':[h['page_id'] for h in hits]}
            cases.append(case)
        # The same target cannot be present before disclosure.
        for project,cutoff,report,page,sha,query in REFERENCES:
            from datetime import date,timedelta
            before=(date.fromisoformat(cutoff)-timedelta(days=1)).isoformat()
            assert report not in {d['metadata']['report_id'] for d in pages(db,project,before)}
    summary={m:{k:sum(c['methods'][m]['metrics'][k] for c in cases)/len(cases) for k in ('hit_at_5','mrr_at_5')} for m in METHODS}
    result={'cases':cases,'macro':summary,'queries':len(cases),'distinct_project_cutoff_scopes':len(indexes),
            'scope':'Target-page retrieval across all available reports, with previously visually checked reference pages. Small development set, not blind, not exhaustive relevance labels. Some tasks include literal values. No new human judgements.'}
    Path('artifacts/project-retrieval.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='cases'},indent=2))
if __name__=='__main__':main()
