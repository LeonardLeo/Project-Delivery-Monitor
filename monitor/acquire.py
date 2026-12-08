"""Bounded API acquisition. Raw responses and PDF bytes stay local."""
import argparse, hashlib,json,re
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen
from .core import connect,ingest

PROJECTS='https://search.worldbank.org/api/v2/projects'
DOCS='https://search.worldbank.org/api/v3/wds'
PILOT=('P171767','P167156','P168756')

def download(url,limit=30*1024*1024):
    def valid(u):
        p=urlsplit(u);return p.scheme=='https' and (p.hostname or '').endswith('.worldbank.org') and not p.username and not p.password
    if not valid(url):raise ValueError('Unsupported source host')
    with urlopen(Request(url,headers={'User-Agent':'ProjectDeliveryMonitor/0.1'}),timeout=60) as res:
        if not valid(res.geturl()):raise ValueError('Unexpected redirect')
        data=res.read(limit+1)
        if len(data)>limit:raise ValueError('Response exceeds size limit')
        return data

def save(root,raw,suffix):
    key=hashlib.sha256(raw).hexdigest();path=root/(key+suffix)
    if path.exists() and path.read_bytes()!=raw:raise ValueError('Cache fingerprint mismatch')
    if not path.exists():path.write_bytes(raw)
    return key

def query(endpoint,params,root):
    url=endpoint+'?'+urlencode(params);raw=download(url,8*1024*1024);sha=save(root,raw,'.json')
    return json.loads(raw),{'url':url,'sha256':sha}

def records(response,key):
    result=response.get(key)
    if not isinstance(result,dict):raise ValueError('Unexpected '+key+' response schema')
    return [(k,v) for k,v in result.items() if isinstance(v,dict)]

def project_ids(value):
    # Require an explicit project ID, rather than title matches.
    return set(re.findall(r'\bP\d{6}\b',json.dumps(value)))

def collect(db,root,ids,max_reports=8):
    from pypdf import PdfReader
    from io import BytesIO
    root.mkdir(parents=True,exist_ok=True);audit=[]
    for pid in ids:
        if not re.fullmatch(r'P\d{6}',pid):raise ValueError('Invalid project')
        p,prov=query(PROJECTS,{'format':'json','id':pid,'rows':10,'fl':'id,project_name,countryname,status,boardapprovaldate,closingdate,totalamt'},root)
        projects=[v for k,v in records(p,'projects') if k==pid or v.get('id')==pid]
        if len(projects)!=1:raise ValueError('Project lookup not unique: '+pid)
        title=projects[0].get('project_name',pid)
        d,source=query(DOCS,{'format':'json','projectid':pid,'docty_exact':'Implementation Status and Results Report','rows':max_reports,'os':0,'fl':'docdt,publishtoextweb_dt,projectid,proid,pdfurl,display_title,docty,repnb','srt':'docdt','order':'desc'},root)
        docs=records(d,'documents');entry={'project':pid,'project_source':prov,'document_query':source,'api_total':d.get('total'),'returned_records':len(docs),'report_limit':max_reports,'reports':[]};audit.append(entry)
        for k,v in docs:
            try:
                if pid not in project_ids([v.get('projectid'),v.get('proid')]):raise ValueError('Project identity not confirmed')
                if 'implementation status and results report' not in str(v.get('docty','')).casefold():raise ValueError('Document type not confirmed')
                url=v['pdfurl'];raw=download(url)
                if not raw.startswith(b'%PDF-'):raise ValueError('Response is not PDF')
                sha=save(root,raw,'.pdf');reader=PdfReader(BytesIO(raw))
                if len(reader.pages)>150:raise ValueError('PDF page limit exceeded')
                pages=[page.extract_text() or '' for page in reader.pages]
                meta={'id':str(k),'project':pid,'project_title':title,'title':v.get('display_title',str(k)),'doc_date':v.get('docdt'),'disclosed':v.get('publishtoextweb_dt'),'url':url,'catalogue_sha256':source['sha256']}
                added=ingest(db,meta,pages,raw)
                entry['reports'].append({'id':k,'sha256':sha,'pages':len(pages),'text_pages':sum(bool(x.strip()) for x in pages),'status':'imported' if added else 'reused'})
            except Exception as exc:entry['reports'].append({'id':k,'status':'failed','reason':str(exc)})
        (root/'audit.json').write_text(json.dumps(audit,indent=2))
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--raw',default='raw');p.add_argument('--projects',nargs='+',default=PILOT);p.add_argument('--max-reports',type=int,default=8);a=p.parse_args()
    if not 1<=a.max_reports<=20 or not 1<=len(a.projects)<=10:raise ValueError('Scope exceeds pilot limits')
    with connect(a.db) as db:result=collect(db,Path(a.raw),a.projects,a.max_reports)
    print(json.dumps(result,indent=2))
    if not any(r['status'] in ('imported','reused') for p in result for r in p['reports']):raise SystemExit('No reports imported')
if __name__=='__main__':main()
