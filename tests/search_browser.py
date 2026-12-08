"""Real-data source retrieval interactions and disclosure boundaries."""
import json
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from monitor.server import Workspace,handler_for
def main():
    workspace=Workspace('delivery.sqlite');server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(workspace))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    out=Path('artifacts/search-screenshots');out.mkdir(parents=True,exist_ok=True)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            for width,height,label in ((1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')):
                page=browser.new_page(viewport={'width':width,'height':height});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                page.get_by_role('link',name='Search source reports').click()
                page.locator('#project').select_option('P171767')
                page.locator('#cutoff').fill('2025-08-07')
                page.locator('#report').select_option('D40036776')
                expect(page.locator('#method')).to_have_value('tfidf')
                page.locator('#method').select_option('bm25')
                page.locator('#q').fill('overall risk rating')
                page.locator('#submit').click()
                expect(page.locator('#export')).to_be_enabled(timeout=30000)
                assert 1<=page.locator('.result').count()<=5
                expect(page.locator('.result .preview mark').first).to_be_visible()
                expect(page.locator('.result pre').first).to_be_hidden()
                page.locator('.result summary').first.focus();page.keyboard.press('Enter')
                expect(page.locator('.result pre').first).to_be_visible()
                page.locator('.result summary').first.click();expect(page.locator('.result pre').first).to_be_hidden()
                with page.expect_download() as dl:page.locator('#export').click()
                result=json.loads(Path(dl.value.path()).read_text())
                assert all(r['report_id']=='D40036776' and r['disclosed']<='2025-08-07' for r in result['hits'])
                assert all(r['sha256']=='3f8062087a333dbba02cf0f14bcfe50b92db141d413456a7014b89f721257626' for r in result['hits'])
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.screenshot(path=out/f'{label}.png',full_page=True)
                page.locator('#cutoff').fill('2025-08-06')
                expect(page.locator('#report option[value=D40036776]')).to_have_count(0)
                expect(page.locator('#export')).to_be_disabled()
                res=page.request.get(f'http://127.0.0.1:{server.server_port}/api/search?project=P171767&cutoff=2025-08-06&report=D40036776&q=risk')
                assert res.status==400
                assert not errors,errors
                page.close();print(label,'source search passed')
            browser.close()
    finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
