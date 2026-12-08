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
from .longitudinal import build
from .narrative import run as narrative_run
from .journal import Journal,Conflict

ROOT=Path(__file__).resolve().parents[1]
def readonly(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    return db

class Workspace:
    def __init__(self,source,journal=None):
        self.source=Path(source).resolve()
        with closing(readonly(self.source)) as db:self.corpus=export(db)
        self.projects={p['id']:p for p in self.corpus['projects']}
        self.cache=OrderedDict()
        self.lock=threading.RLock()
        self.review_cache=OrderedDict()
        journal_path=Path(journal).resolve() if journal else self.source.with_name(self.source.stem+'-decisions.sqlite')
        if journal_path==self.source:raise ValueError('Journal must be separate from source database')
        self.journal=Journal(journal_path)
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
    def review_records(self,project,cutoff):
        available=self.scope(project,cutoff)
        key=(project,cutoff)
        with self.lock:
            if key not in self.review_cache:
                with closing(readonly(self.source)) as db:reports=[details(db,r) for r in available]
                self.review_cache[key]=build({'id':project,'reports':reports},cutoff)
                while len(self.review_cache)>3:self.review_cache.popitem(last=False)
            self.review_cache.move_to_end(key)
            return self.review_cache[key]
    def review_page(self,project,cutoff,priority,offset):
        if priority not in ('all','investigate','review','coverage') or offset<0 or offset>1000000:raise ValueError('Invalid filter')
        records=self.review_records(project,cutoff)
        filtered=[r for r in records if priority=='all' or r['priority']==priority]
        return {'total':len(filtered),'offset':offset,'limit':12,
                'counts':{p:sum(r['priority']==p for r in records) for p in ('investigate','review','coverage')},
                'rows':[{k:r[k] for k in ('review_id','kind','label','earlier_date','later_date','status','priority','flags')} for r in filtered[offset:offset+12]]}
    def review_detail(self,project,cutoff,key):
        record=next((r for r in self.review_records(project,cutoff) if r['review_id']==key),None)
        if record is None:raise ValueError('Review record outside selected scope')
        return {'record':record,'decision':self.journal.get(key)}
    def narrative(self,project,cutoff):
        self.scope(project,cutoff)
        with closing(readonly(self.source)) as db:return narrative_run(db,cutoff,project)
    def page(self,name,active):
        # Consistent navigation for every live research view. The standalone
        # example remains usable without a server.
        links=(('/','Report comparison'),('/delivery','Delivery analysis'),
               ('/review','Review register'),('/narrative','Narrative comparison'),
               ('/search','Search source reports'))
        nav=''.join('<a href="'+path+'"'+(' aria-current="page"' if path==active else '')+'>'+label+'</a>' for path,label in links)
        header='<header class="research-header"><div class="research-brand"><strong>Project Delivery Monitor</strong>'+('<span id="mode"></span>' if active=='/' else '')+'</div><nav aria-label="Research views">'+nav+'</nav></header>'
        css="""
.research-header{display:flex;flex-wrap:wrap;gap:9px 20px;align-items:center;padding:12px 4vw;background:#182b42;color:white}
.research-brand{display:flex;align-items:center;gap:10px;min-width:0}.research-header nav{display:flex;flex-wrap:wrap;gap:3px 12px;align-items:center}
.research-header nav a{color:#e0eaf6;text-decoration:none;font-size:12px;line-height:1.4;border-bottom:2px solid transparent;padding:5px 0}
.research-header nav a[aria-current=page]{color:#fff;border-color:#e1ad79;font-weight:700}
.research-header nav a:focus-visible{outline:2px solid #e1ad79;outline-offset:2px}
@media(max-width:720px){.research-header{display:block;padding:9px 4vw}.research-header nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2px 9px;margin-top:6px;justify-content:start}.research-header nav a{font-size:11px;white-space:normal;overflow-wrap:anywhere;min-height:32px;display:flex;align-items:center}.research-brand{justify-content:space-between}.research-brand strong{font-size:13px}}
"""
        raw=(ROOT/'web'/name).read_text()
        start=raw.index('<header>');end=raw.index('</header>',start)+len('</header>')
        return (raw[:start]+header+raw[end:]).replace('</style>',css+'</style>',1)
    def html(self):
        payload=json.dumps(self.corpus,ensure_ascii=False).replace('<','\\u003c')
        return self.page('workspace.html','/').replace('__PAYLOAD__',payload)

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
                elif url.path=='/narrative':self.send(200,workspace.page('narrative.html','/narrative').encode(),'text/html')
                elif url.path=='/api/narrative':self.send(200,workspace.narrative(get('project'),get('cutoff')))
                elif url.path=='/review':self.send(200,workspace.page('review.html','/review').encode(),'text/html')
                elif url.path=='/api/review':self.send(200,workspace.review_page(get('project'),get('cutoff'),get('priority','all'),int(get('offset','0'))))
                elif url.path=='/api/review/detail':self.send(200,workspace.review_detail(get('project'),get('cutoff'),get('key')))
                elif url.path=='/delivery':self.send(200,workspace.page('delivery.html','/delivery').encode(),'text/html')
                elif url.path=='/api/portfolio':self.send(200,workspace.portfolio(get('cutoff')))
                elif url.path=='/api/delivery':self.send(200,workspace.delivery(get('project'),get('cutoff'),get('report')))
                elif url.path=='/search':self.send(200,workspace.page('search.html','/search').encode(),'text/html')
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
        def do_POST(self):
            hosts=[f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}']
            host=self.headers.get('Host')
            if host not in hosts or self.headers.get('Origin')!='http://'+host:
                self.send(403,{'error':'Same-origin local request required'});return
            try:
                if self.path!='/api/review/decision':self.send(404,{'error':'Not found'});return
                if self.headers.get_content_type()!='application/json':raise ValueError('JSON required')
                length=int(self.headers.get('Content-Length','0'))
                if not 1<=length<=12000:raise ValueError('Request size')
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict) or set(body)!= {'project','cutoff','key','state','note','expected'}:raise ValueError('Invalid decision fields')
                workspace.review_detail(body['project'],body['cutoff'],body['key'])
                self.send(200,workspace.journal.save(body['key'],body['state'],body['note'],body['expected']))
            except Conflict:self.send(409,{'error':'Decision changed; reload the record'})
            except (ValueError,TypeError,KeyError):self.send(400,{'error':'Invalid decision or record outside scope'})
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--port',type=int,default=8000);p.add_argument('--journal');a=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),handler_for(Workspace(a.db,a.journal)))
    print(f'Open http://127.0.0.1:{server.server_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
