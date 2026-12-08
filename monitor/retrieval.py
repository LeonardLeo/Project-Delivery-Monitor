"""Page-grounded retrieval; no generated answers or external model calls."""
import argparse,json,math,re,time
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from .core import connect,iso

METHODS=('tfidf','bm25','dense','hybrid')
def pages(db,project,cutoff,report_id=None):
    cutoff=iso(cutoff)
    if not cutoff:raise ValueError('Availability cutoff required')
    sql='SELECT r.id,r.project,r.disclosed,r.doc_date,r.fingerprint,r.url,p.number,p.text FROM report r JOIN page p ON p.report_id=r.id WHERE r.project=? AND r.disclosed IS NOT NULL AND r.disclosed<=?'
    args=[project,cutoff]
    if report_id is not None:sql+=' AND r.id=?';args.append(report_id)
    docs=[]
    for r in db.execute(sql+' ORDER BY r.id,p.number',args):
        if not r['text'].strip():continue
        docs.append({'doc_id':r['id']+':'+str(r['number']),'text':r['text'],
          'metadata':{'report_id':r['id'],'project':r['project'],'disclosed':r['disclosed'],
                      'doc_date':r['doc_date'],'sha256':r['fingerprint'],'url':r['url'],'page':r['number']}})
    return docs

class Search:
    def __init__(self,docs):
        from buildml.rag.corpus import corpus_from_documents
        from buildml.rag.index import build_index
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.docs={d['doc_id']:d for d in docs}
        if not docs:raise ValueError('No available source pages')
        self.index=build_index(corpus_from_documents(docs),embedder='hashing',chunk_size=1000,chunk_overlap=120)
        self.chunks=list(self.index.chunks);self.lookup={c.chunk_id:c for c in self.chunks}
        if not self.chunks:raise ValueError('No chunks')
        for c in self.chunks:
            if self.docs[c.doc_id]['text'][c.start_char:c.end_char]!=c.text:
                raise ValueError('Chunk source offset mismatch')
        self.vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True)
        self.matrix=self.vectorizer.fit_transform([c.text for c in self.chunks])
    def search(self,query,method='tfidf',k=5):
        if not isinstance(query,str) or not query.strip() or len(query)>500 or method not in METHODS or not 1<=k<=20:raise ValueError('Invalid query')
        if method=='tfidf':
            scores=(self.matrix@self.vectorizer.transform([query]).T).toarray().ravel()
            ranked=sorted(zip(self.chunks,scores),key=lambda x:(-x[1],x[0].chunk_id))
        else:
            from buildml.rag.retrieve import retrieve
            result=retrieve(self.index,query,k=min(len(self.chunks),max(50,k*10)),mode=method,rerank=False)
            if result.mode!=method:raise ValueError('Unexpected retrieval mode')
            ranked=[(self.lookup[h.chunk_id],h.score) for h in result.hits]
        found=[];seen=set()
        tokens=set(re.findall(r'\w+',query.casefold()))
        for c,score in ranked:
            if not math.isfinite(float(score)):raise ValueError('Nonfinite score')
            if score<=0 or not tokens.intersection(re.findall(r'\w+',c.text.casefold())):continue
            if c.doc_id in seen:continue
            seen.add(c.doc_id);source=self.docs[c.doc_id]
            found.append({'rank':len(found)+1,'score':float(score),'page_id':c.doc_id,'chunk_id':c.chunk_id,
                          'start_char':c.start_char,'end_char':c.end_char,'text':c.text,**source['metadata']})
            if len(found)==k:break
        return found

def metrics(hits,relevant,k=5):
    ids=[h['page_id'] for h in hits[:k]]
    ranks=[i+1 for i,p in enumerate(ids) if p in relevant]
    return {'hit_at_5':float(bool(ranks)),'mrr_at_5':1/ranks[0] if ranks else 0.,
            'recall_at_5':len(ranks)/len(relevant)}

def evaluate(db):
    from importlib.metadata import version
    queries={'objective_rating':'assessment of progress toward achieving the development objective',
             'implementation_rating':'current implementation progress performance rating',
             'risk_rating':'overall risk classification',
             'closing_date':'planned date for operation completion or cancellation'}
    results=[];coverage=defaultdict(int);index_pages=0;chunks=0
    for row in db.execute('SELECT id,project,disclosed FROM report WHERE disclosed IS NOT NULL ORDER BY project,id'):
        docs=pages(db,row['project'],row['disclosed'],row['id'])
        if not docs:continue
        search=Search(docs);index_pages+=len(docs);chunks+=len(search.chunks)
        for field,query in queries.items():
            relevant={row['id']+':'+str(r[0]) for r in db.execute('SELECT DISTINCT page FROM candidate WHERE report_id=? AND field=? AND value IN (SELECT value FROM candidate WHERE report_id=? AND field=? GROUP BY field HAVING count(DISTINCT value)=1)',(row['id'],field,row['id'],field))}
            if not relevant:continue
            if not relevant<=search.docs.keys():raise ValueError('Reference page missing from index')
            coverage[field]+=1
            case={'report':row['id'],'project':row['project'],'field':field,'query':query,'relevant_pages':sorted(relevant),'methods':{}}
            for method in METHODS:
                hits=search.search(query,method)
                assert all(h['report_id']==row['id'] and h['disclosed']<=row['disclosed'] for h in hits)
                case['methods'][method]={'metrics':metrics(hits,relevant),'hits':[{'page_id':h['page_id'],'score':h['score']} for h in hits]}
            results.append(case)
    if not results:raise ValueError('No eligible reference queries')
    aggregates={m:{key:sum(r['methods'][m]['metrics'][key] for r in results)/len(results) for key in ('hit_at_5','mrr_at_5','recall_at_5')} for m in METHODS}
    # Independently inspected Niger reference: the four labels come from a visual source check.
    manual=[r for r in results if r['report']=='D40036776']
    expected={'objective_rating':'D40036776:1','implementation_rating':'D40036776:1','risk_rating':'D40036776:1','closing_date':'D40036776:10'}
    assert {r['field'] for r in manual}==set(expected)
    manual_metrics={m:{key:sum(metrics(r['methods'][m]['hits'],{expected[r['field']]})[key] for r in manual)/len(manual) for key in ('hit_at_5','mrr_at_5','recall_at_5')} for m in METHODS}
    return {'buildml_version':version('buildml'),'queries':len(results),'indexed_pages':index_pages,'chunks':chunks,
            'coverage':dict(coverage),'macro':aggregates,'visual_reference_queries':len(manual),'visual_reference_metrics':manual_metrics,
            'cases':results,'limitations':'Within-report page retrieval. Main reference labels are derived from resolved extraction candidates; not independent relevance judgements. Four queries use independently inspected source page labels. Hashing-based retrieval is lexical, not pretrained semantic embedding. Top-k ranking is not an answer or calibrated relevance probability.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--output',default='artifacts/retrieval-evaluation.json');p.add_argument('--query');p.add_argument('--project');p.add_argument('--cutoff');p.add_argument('--report');p.add_argument('--method',choices=METHODS,default='tfidf');a=p.parse_args()
    with closing(connect(a.db)) as db:
        if a.query:
            docs=pages(db,a.project,a.cutoff,a.report)
            print(json.dumps(Search(docs).search(a.query,a.method) if docs else [],indent=2));return
        result=evaluate(db)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='cases'},indent=2))
if __name__=='__main__':main()
