import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from monitor.server import Workspace,handler_for
def main():
    out=Path('artifacts/review-screenshots');out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        journal=Path(tmp)/'journal.sqlite'
        workspace=Workspace('delivery.sqlite',journal)
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(workspace));t=Thread(target=server.serve_forever,daemon=True);t.start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                for width,height,label in ((1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')):
                    page=browser.new_page(viewport={'width':width,'height':height});errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(url+'/review')
                    page.locator('#project').select_option('P171767')
                    expect(page.locator('.queue-stat')).to_have_count(4)
                    assert page.locator('#queue-summary').evaluate('(n)=>n.scrollWidth<=n.clientWidth+1')
                    if width<=650:
                        assert page.locator('#queue-summary').evaluate('(n)=>getComputedStyle(n).gridTemplateColumns.split(\" \").length')==4
                    page.locator('.queue-stat[data-priority=investigate]').click()
                    expect(page.locator('#priority')).to_have_value('investigate')
                    expect(page.locator('.queue-stat[data-priority=investigate]')).to_have_attribute('aria-pressed','true')
                    expect(page.locator('.record').first).to_be_visible()
                    page.locator('.record').first.click()
                    expect(page.locator('#detail')).to_be_visible()
                    page.locator('#state').select_option('investigate')
                    page.locator('#note').fill('Verify the original observation date and reported unit.')
                    page.locator('#save').click()
                    expect(page.locator('#message')).to_have_text('Decision saved')
                    page.locator('.record').first.click()
                    expect(page.locator('#detail')).to_be_visible()
                    expect(page.locator('#evidence summary').first).to_be_visible()
                    expect(page.locator('.evidence-column')).to_have_count(2)
                    expect(page.locator('#note')).to_have_value('Verify the original observation date and reported unit.')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    assert not errors,errors
                    page.locator('#evidence summary').first.click()
                    if width>=1100:
                        page.locator('#evidence .evidence-column').last.locator('summary').first.click()
                    page.evaluate('window.scrollTo(0,0)')
                    page.screenshot(path=out/f'{label}.png',full_page=True)
                    # Outside-scope keys and cross-origin writes must fail.
                    assert page.request.post(url+'/api/review/decision',data={'project':'P171767'},headers={'Origin':'https://example.org'}).status==403
                    page.close();print(label,'review journal passed')
                browser.close()
        finally:server.shutdown();server.server_close();t.join()
if __name__=='__main__':main()
