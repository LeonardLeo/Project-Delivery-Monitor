"""Read-only local research server for report comparison and source retrieval."""
import argparse,json,sqlite3,threading,logging
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from .core import export,iso
from .retrieval import pages,Search,METHODS
from .delivery import milestones,details

ROOT=Path(__file__).resolve().parents[1]
def readonly(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    return db

class Workspace:
    def __init__(self,source):
        self.source=Path(source).resolve()
        with closing(readonly(self.source)) as db:self.corpus=export(db)
        self.projects={p['id']:p for p in self.corpus['projects']}
        self.cache=OrderedDict()
        self.lock=threading.RLock()
    def scope(self,project,cutoff):
        if project not in self.projects:raise ValueError('Unknown project')
        if not cutoff or iso(cutoff)!=cutoff:raise ValueError('ISO cutoff required')
        return [r for r in self.projects[project]['reports'] if r['disclosed'] and r['disclosed']<=cutoff]
    def search(self,project,cutoff,query,method,report_id=None):
        available=self.scope(project,cutoff)
        if not query or not query.strip() or len(query)>500 or method not in METHODS:raise ValueError('Invalid search')
        if report_id and report_id not in {r['id'] for r in available}:raise ValueError('Report unavailable in selected scope')
        key=(project,cutoff,report_id)
        # The source database must remain closed to writers while this server is running.
        with self.lock:
            if key not in self.cache:
                with closing(readonly(self.source)) as db:docs=pages(db,project,cutoff,report_id)
                self.cache[key]=Search(docs) if docs else None
                while len(self.cache)>3:self.cache.popitem(last=False)
            self.cache.move_to_end(key)
            search=self.cache[key]
            hits=search.search(query,method,5) if search else []
        return {'project':project,'cutoff':cutoff,'report':report_id,'method':method,
                'available_reports':len(available),'hits':hits,'query':query}
    def portfolio(self,cutoff):
        rows=[]
        for p in self.projects.values():
            available=self.scope(p['id'],cutoff)
            m=milestones(available,cutoff)
            rows.append({'id':p['id'],'title':p['title'],'milestones':m,
                         'reports':[{k:r[k] for k in ('id','doc_date','disclosed','title')} for r in available]})
        return {'cutoff':cutoff,'projects':rows}
    def delivery(self,project,cutoff,report_id):
        reports=self.scope(project,cutoff)
        selected=next((r for r in reports if r['id']==report_id),None)
        if selected is None:raise ValueError('Report unavailable in selected scope')
        with closing(readonly(self.source)) as db:return details(db,selected)
    def html(self):
        payload=json.dumps(self.corpus,ensure_ascii=False).replace('<','\\u003c')
        return (ROOT/'web/workspace.html').read_text().replace('__PAYLOAD__',payload).replace('<span id="mode"></span>','<nav style="display:flex;gap:12px;flex-wrap:wrap"><a href="/delivery" style="color:#fff">Delivery analysis</a><a href="/search" style="color:#fff">Search source reports</a></nav><span id="mode"></span>')

def handler_for(workspace):
    class Handler(BaseHTTPRequestHandler):
        timeout=15
        def send(self,status,body,ctype='application/json'):
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
            self.send_response(status);self.send_header('Content-Type',ctype+'; charset=utf-8')
            self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.headers.get_all('Host',[]) not in [[f'127.0.0.1:{self.server.server_port}'],[f'localhost:{self.server.server_port}']]:
                self.send(403,{'error':'Local host required'});return
            try:
                if len(self.path)>4096:raise ValueError('Request too long')
                url=urlsplit(self.path);q=parse_qs(url.query,max_num_fields=6,keep_blank_values=True)
                if any(len(v)!=1 for v in q.values()):raise ValueError('Repeated parameter')
                def get(k,default=None):return q.get(k,[default])[0]
                if url.path=='/':self.send(200,workspace.html().encode(),'text/html')
                elif url.path=='/delivery':self.send(200,(ROOT/'web/delivery.html').read_bytes(),'text/html')
                elif url.path=='/api/portfolio':self.send(200,workspace.portfolio(get('cutoff')))
                elif url.path=='/api/delivery':self.send(200,workspace.delivery(get('project'),get('cutoff'),get('report')))
                elif url.path=='/search':self.send(200,(ROOT/'web/search.html').read_bytes(),'text/html')
                elif url.path=='/api/projects':
                    self.send(200,[{'id':p['id'],'title':p['title']} for p in workspace.projects.values()])
                elif url.path=='/api/reports':
                    self.send(200,[{k:r[k] for k in ('id','doc_date','disclosed','title')} for r in workspace.scope(get('project'),get('cutoff'))])
                elif url.path=='/api/search':self.send(200,workspace.search(get('project'),get('cutoff'),get('q'),get('method','tfidf'),get('report') or None))
                else:self.send(404,{'error':'Not found'})
            except (ValueError,TypeError):self.send(400,{'error':'Invalid request or unavailable report'})
            except ImportError:self.send(503,{'error':'Install the optional retrieval requirements'})
            except Exception:
                logging.exception('Search request failed')
                self.send(500,{'error':'Search failed; inspect server logs'})
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--port',type=int,default=8000);a=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),handler_for(Workspace(a.db)))
    print(f'Open http://127.0.0.1:{server.server_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
