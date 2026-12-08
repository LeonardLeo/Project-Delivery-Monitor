"""Real-data report comparison, navigation and source export checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from monitor.server import Workspace,handler_for
def main():
    out=Path('artifacts/comparison-screenshots');out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(Workspace('delivery.sqlite',Path(tmp)/'journal.sqlite')))
        t=Thread(target=server.serve_forever,daemon=True);t.start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                for width,height,label in ((1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')):
                    page=browser.new_page(viewport={'width':width,'height':height});errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(url)
                    expect(page.locator('header nav a')).to_have_count(5)
                    if page.locator('#project-select').is_visible():page.locator('#project-select').select_option('P171767')
                    else:page.locator('#projects button').filter(has_text='P171767').click()
                    page.locator('#cutoff').fill('2025-08-07')
                    earlier=page.locator('#earlier option').filter(has_text='2025-06-19').first.get_attribute('value')
                    page.locator('#earlier').select_option(earlier)
                    page.locator('#later').select_option('D40036776')
                    expect(page.locator('#summary')).to_contain_text('3 changed fields')
                    expect(page.locator('#comparison-brief')).to_contain_text('+184 days')
                    expect(page.locator('#comparison-brief')).to_contain_text('2026-12-31')
                    page.locator('#rows button').first.click()
                    expect(page.locator('#detail')).to_contain_text('Source page')
                    expect(page.locator('#rows button').first).to_have_attribute('aria-pressed','true')
                    expect(page.locator('.field-strip span')).to_have_count(4)
                    if width>=1200:
                        assert page.locator('#detail').bounding_box()['x']>page.locator('.comparison-table').bounding_box()['x']
                    expect(page.locator('#project-select')).to_be_visible()
                    assert page.locator('#rows button').evaluate_all('(nodes)=>nodes.every(n=>n.scrollWidth<=n.clientWidth+1 && getComputedStyle(n).whiteSpace===\"nowrap\")')
                    if width<=650:
                        assert page.locator('#rows tr').first.evaluate('(n)=>getComputedStyle(n).display')=='grid'
                        expect(page.locator('#rows tr').first.locator('td').nth(1)).to_have_attribute('data-label','Earlier')
                    with page.expect_download() as dl:page.locator('#export').click()
                    data=json.loads(Path(dl.value.path()).read_text())
                    assert data['project']=='P171767' and data['later']['id']=='D40036776'
                    assert sum(r['status']=='changed' for r in data['rows'])==3
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.evaluate('window.scrollTo(0,0)')
                    if width>=1100:
                        assert page.locator('header').evaluate('(n)=>n.getBoundingClientRect().top')==0
                    page.screenshot(path=out/f'{label}.png',full_page=True)
                    for path in ('/delivery','/review','/narrative','/search'):
                        page.goto(url+path)
                        expect(page.locator('header nav a')).to_have_count(5)
                        expect(page.locator('header nav a[aria-current=page]')).to_have_attribute('href',path)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    assert not errors,errors
                    page.close();print(label,'live comparison and navigation passed')
                browser.close()
        finally:server.shutdown();server.server_close();t.join()
if __name__=='__main__':main()
