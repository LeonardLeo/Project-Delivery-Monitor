"""Loopback concurrency, source immutability and journal conflict/recovery checks."""
import hashlib,json,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
from monitor.server import Workspace,handler_for

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    source=Path('delivery.sqlite');before=digest(source)
    with TemporaryDirectory() as tmp:
        journal=Path(tmp)/'journal.sqlite';w=Workspace(source,journal)
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(w));t=Thread(target=server.serve_forever,daemon=True);t.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def request(path,body=None,headers=None):
            h=dict(headers or {})
            if body is not None:h.update({'Content-Type':'application/json'})
            req=Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=h)
            try:
                with urlopen(req,timeout=30) as res:return res.status,json.loads(res.read())
            except HTTPError as e:return e.code,json.loads(e.read())
        scope={'project':'P171767','cutoff':'2025-08-07'}
        q=urlencode(scope)
        paths=['/api/review?'+q,'/api/narrative?'+q,'/api/delivery?'+q+'&report=D40036776','/api/search?'+q+'&q=overall+risk+rating&method=tfidf']
        baselines={p:request(p) for p in paths}
        assert all(s==200 for s,_ in baselines.values())
        outcomes=[]
        for clients in (1,4,8):
            start=time.perf_counter()
            with ThreadPoolExecutor(max_workers=clients) as pool:
                responses=list(pool.map(request,paths*4))
            assert all(r==baselines[p] for p,r in zip(paths*4,responses))
            outcomes.append({'clients':clients,'responses':len(responses),'seconds':round(time.perf_counter()-start,4)})
        records=baselines[paths[0]][1]['rows'];assert records
        body={**scope,'key':records[0]['review_id'],'state':'investigate','note':'Reliability test only','expected':0}
        with ThreadPoolExecutor(max_workers=2) as pool:
            writes=list(pool.map(lambda _:request('/api/review/decision',body,{'Origin':base}),range(2)))
        assert sorted(s for s,_ in writes)==[200,409]
        assert request('/api/review/decision',body,{'Origin':'https://example.org'})[0]==403
        assert request('/api/review/decision',dict(body,key='0'*64),{'Origin':base})[0]==400
        assert request('/api/review?'+q+'&offset=-1')[0]==400
        assert request('/api/review?'+q+'&project=P168756')[0]==400
        assert request('/api/delivery?project=P171767&cutoff=2025-08-06&report=D40036776')[0]==400
        assert request('/api/reports?'+q,headers={'Host':'example.org'})[0]==403
        server.shutdown();server.server_close();t.join()
        restarted=Workspace(source,journal)
        current=restarted.review_detail(**scope,key=body['key'])['decision']
        assert current['current']['revision']==1 and current['current']['note']==body['note']
        assert len(current['history'])==1
        assert digest(source)==before
        result={'concurrent_batches':outcomes,'responses_checked':sum(r['responses'] for r in outcomes),
                'simultaneous_writes':[s for s,_ in writes],'invalid_request_checks':6,
                'journal_reopened':True,'source_sha256_unchanged':True,'scope':'Local bounded workload; not a production load or comprehensive penetration test.'}
    Path('artifacts/reliability.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
