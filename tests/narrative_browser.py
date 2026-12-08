import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from monitor.server import Workspace,handler_for
def main():
    out=Path('artifacts/narrative-screenshots');out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        w=Workspace('delivery.sqlite',Path(tmp)/'journal.sqlite')
        s=ThreadingHTTPServer(('127.0.0.1',0),handler_for(w));t=Thread(target=s.serve_forever,daemon=True);t.start()
        url=f'http://127.0.0.1:{s.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                for width,height,label in ((1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')):
                    page=browser.new_page(viewport={'width':width,'height':height});errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(url+'/narrative')
                    expect(page.locator('header nav a')).to_have_count(5)
                    expect(page.locator('header nav a[aria-current=page]')).to_have_text('Narrative comparison')
                    page.locator('#project').select_option('P171767')
                    page.locator('#cutoff').fill('2025-08-07')
                    pair=page.locator('.pair').filter(has_text='2025-06-19 → 2025-08-07')
                    expect(pair).to_have_count(1);pair.click()
                    expect(page.locator('#export')).to_be_enabled()
                    expect(page.locator('#sources')).to_contain_text('D40036776')
                    with page.expect_download() as dl:page.locator('#export').click()
                    result=json.loads(Path(dl.value.path()).read_text())
                    ref=next(r for r in result['later_sources'] if r['id']=='D40036776')
                    assert ref['sections'][0]['page']==2
                    assert all(r['disclosed']<='2025-08-07' for r in result['earlier_sources']+result['later_sources'])
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    if result['changes']:
                        expect(page.locator('#page')).to_contain_text('Edit 1 of')
                        assert page.locator('.diff mark').count()>0
                        assert page.locator('.diff').count()==1
                        if len(result['changes'])>1:
                            page.locator('#next').click();expect(page.locator('#page')).to_contain_text('Edit 2 of')
                            page.locator('#prev').click();expect(page.locator('#page')).to_contain_text('Edit 1 of')
                    if width<=720 and result['changes']:
                        expect(page.locator('.diff [data-side=earlier]').first).to_be_visible()
                        expect(page.locator('.diff [data-side=later]').first).to_be_hidden()
                        page.locator('.passage-switch [data-side=later]').click()
                        expect(page.locator('.diff [data-side=later]').first).to_be_visible()
                        expect(page.locator('.diff [data-side=earlier]').first).to_be_hidden()
                    page.screenshot(path=out/f'{label}.png',full_page=True)
                    page.locator('#cutoff').fill('2025-08-06')
                    expect(pair).to_have_count(0)
                    expect(page.locator('#export')).to_be_disabled()
                    assert not errors,errors
                    page.close();print(label,'narrative comparison passed')
                browser.close()
        finally:s.shutdown();s.server_close();t.join()
if __name__=='__main__':main()
