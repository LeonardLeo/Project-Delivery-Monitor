"""Bounded API acquisition. Raw responses and PDF bytes stay local."""
import argparse, hashlib,json,re
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from tempfile import NamedTemporaryFile
from time import sleep
from .core import connect,ingest,iso,report

PROJECTS='https://search.worldbank.org/api/v2/projects'
DOCS='https://search.worldbank.org/api/v3/wds'
PILOT=('P171767','P167156','P168756')

def valid(url):
    p=urlsplit(url)
    return p.scheme=='https' and (p.hostname or '').endswith('.worldbank.org') and not p.username and not p.password and p.port in (None,443)

def secure_url(url):
    # Legacy publisher links may use HTTP. Upgrade only verified publisher hosts.
    if isinstance(url,str) and url.startswith('http://'):
        url='https://'+url[7:]
    if not isinstance(url,str) or not valid(url):raise ValueError('Unsupported source host')
    return url

class RedirectGuard(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not valid(newurl):raise ValueError('Unexpected redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download(url,limit=30*1024*1024):
    url=secure_url(url)
    opener=build_opener(RedirectGuard())
    for attempt in range(3):
        try:
            with opener.open(Request(url,headers={'User-Agent':'ProjectDeliveryMonitor/0.2'}),timeout=60) as res:
                if not valid(res.geturl()):raise ValueError('Unexpected redirect')
                data=res.read(limit+1)
                if len(data)>limit:raise ValueError('Response exceeds size limit')
                return data
        except HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==2:raise
        except (URLError,TimeoutError):
            if attempt==2:raise
        sleep(2**attempt)

def availability(record):
    dates={k:iso(record.get(k)) for k in ('disclosure_date','publishtoextweb_dt')}
    known=[v for v in dates.values() if v]
    # Where both fields exist, require both disclosure and external publication.
    return (max(known) if known else None),dates


def save(root,raw,suffix):
    key=hashlib.sha256(raw).hexdigest();path=root/(key+suffix)
    if path.exists() and path.read_bytes()!=raw:raise ValueError('Cache fingerprint mismatch')
    if not path.exists():
        with NamedTemporaryFile(dir=root,suffix='.part',delete=False) as out:
            staged=Path(out.name);out.write(raw)
        try:staged.replace(path)
        finally:staged.unlink(missing_ok=True)
    return key

def query(endpoint,params,root):
    url=endpoint+'?'+urlencode(params);raw=download(url,8*1024*1024);sha=save(root,raw,'.json')
    return json.loads(raw),{'url':url,'sha256':sha}

def records(response,key):
    result=response.get(key)
    if not isinstance(result,dict):raise ValueError('Unexpected '+key+' response schema')
    return [(k,v) for k,v in result.items() if isinstance(v,dict) and k!='facets']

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
        d,source=query(DOCS,{'format':'json','projectid':pid,'docty_exact':'Implementation Status and Results Report','rows':max_reports,'os':0,'fl':'docdt,disclosure_date,publishtoextweb_dt,projectid,proid,pdfurl,display_title,docty,repnb,lang,disclstat','srt':'docdt','order':'desc'},root)
        docs=records(d,'documents');entry={'project':pid,'project_source':prov,'document_query':source,'api_total':d.get('total'),'returned_records':len(docs),'report_limit':max_reports,'reports':[]};audit.append(entry)
        for k,v in docs[:max_reports]:
            try:
                if pid not in project_ids([v.get('projectid'),v.get('proid')]):raise ValueError('Project identity not confirmed')
                if 'implementation status and results report' not in str(v.get('docty','')).casefold():raise ValueError('Document type not confirmed')
                url=secure_url(v['pdfurl']);raw=download(url)
                if not raw.startswith(b'%PDF-'):raise ValueError('Response is not PDF')
                sha=save(root,raw,'.pdf');reader=PdfReader(BytesIO(raw))
                if len(reader.pages)>150:raise ValueError('PDF page limit exceeded')
                pages=[page.extract_text() or '' for page in reader.pages]
                if not any(re.search(r'\b'+pid+r'\b',page) for page in pages[:2]):raise ValueError('Project identity not found in PDF opening pages')
                disclosed,dates=availability(v)
                issue=None
                if disclosed and disclosed<iso(v.get('docdt')):
                    issue='catalogue availability predates document date';disclosed=None
                layout_pages=[page.extract_text(extraction_mode='layout') or '' for page in reader.pages]
                meta={'id':str(k),'project':pid,'project_title':title,'title':v.get('display_title',str(k)),'doc_date':v.get('docdt'),'disclosed':disclosed,'availability_fields':dates,'availability_issue':issue,'language':v.get('lang'),'report_number':v.get('repnb'),'project_catalogue_sha256':prov['sha256'],'url':url,'catalogue_sha256':source['sha256']}
                added=ingest(db,meta,pages,raw,layout_pages)
                result=report(db,str(k))
                entry['reports'].append({'id':k,'sha256':sha,'pages':len(pages),'text_pages':sum(bool(x.strip()) for x in pages),'disclosed':disclosed,'availability_fields':dates,'availability_issue':issue,'language':v.get('lang'),'report_number':v.get('repnb'),'field_status':{f:x['status'] for f,x in result['fields'].items()},'status':'imported' if added else 'reused'})
            except Exception as exc:entry['reports'].append({'id':k,'status':'failed','reason':str(exc),'catalogue_document_date':v.get('docdt'),'catalogue_disclosure_date':v.get('disclosure_date'),'catalogue_language':v.get('lang')})
        (root/'audit.json').write_text(json.dumps(audit,indent=2))
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='delivery.sqlite');p.add_argument('--raw',default='raw');p.add_argument('--projects',nargs='+',default=PILOT);p.add_argument('--max-reports',type=int,default=8);a=p.parse_args()
    if not 1<=a.max_reports<=20 or not 1<=len(a.projects)<=10:raise ValueError('Scope exceeds pilot limits')
    with connect(a.db) as db:result=collect(db,Path(a.raw),a.projects,a.max_reports)
    print(json.dumps(result,indent=2))
    if any(sum(r['status'] in ('imported','reused') for r in p['reports'])<2 for p in result):raise SystemExit('Insufficient reports for at least one pilot project')
if __name__=='__main__':main()
