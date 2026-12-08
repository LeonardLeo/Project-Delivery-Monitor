"""Source-derived portfolio and report detail browser acceptance."""
import json
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from monitor.server import Workspace,handler_for
def main():
    server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(Workspace('delivery.sqlite')))
    t=Thread(target=server.serve_forever,daemon=True);t.start()
    out=Path('artifacts/delivery-screenshots');out.mkdir(parents=True,exist_ok=True)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            for w,h,label in ((1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')):
                page=browser.new_page(viewport={'width':w,'height':h});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}/delivery')
                expect(page.locator('#portfolio tr')).to_have_count(3)
                expect(page.locator('#portfolio-viz .bar-row')).to_have_count(3)
                page.locator('#cutoff').fill('2025-08-07')
                expect(page.locator('#portfolio-status')).to_contain_text('2025-08-07')
                page.get_by_role('button',name='Inspect P171767',exact=True).click()
                expect(page.locator('#report option[value=D40036776]')).to_have_count(1)
                page.locator('#report').select_option('D40036776')
                expect(page.locator('#report-info')).to_contain_text('D40036776')
                expect(page.locator('#rows')).to_contain_text('+184 days')
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path=out/f'{label}-milestones.png',full_page=True)
                page.locator('[data-view=loans]').click()
                expect(page.locator('#portfolio-content')).to_be_hidden()
                expect(page.locator('#project-picker')).to_have_value('P171767')
                page.locator('#toggle-portfolio').click()
                expect(page.locator('#portfolio-content')).to_be_visible()
                page.locator('#toggle-portfolio').click()
                expect(page.locator('#portfolio-content')).to_be_hidden()
                expect(page.locator('#rows')).to_contain_text('59.39')
                expect(page.locator('#detail-viz')).to_contain_text('59.39%')
                page.get_by_role('button',name='Inspect IDA-69840',exact=True).click()
                expect(page.locator('#evidence')).to_contain_text('page 9')
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path=out/f'{label}-loans.png',full_page=True)
                page.locator('[data-view=indicators]').click()
                expect(page.locator('#rows')).to_contain_text('2,433,714')
                expect(page.locator('#chart-indicator')).to_be_visible()
                expect(page.locator('#detail-viz .bar-row')).to_have_count(4)
                expect(page.locator('#portfolio-content')).to_be_hidden()
                page.locator('#chart-indicator').select_option('1')
                expect(page.locator('#detail-viz')).to_contain_text('972,817')
                page.locator('#chart-indicator').select_option('0')
                expect(page.locator('#detail-viz')).to_contain_text('2,433,714')
                with page.expect_download() as dl:page.locator('#report-export').click()
                exported=json.loads(Path(dl.value.path()).read_text());assert exported['id']=='D40036776' and len(exported['loans'])==3
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path=out/f'{label}-indicators.png',full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if w<=650:
                    assert page.locator('.scroll').evaluate_all('(nodes)=>nodes.filter(n=>n.offsetWidth>0).every(n=>n.scrollWidth<=n.clientWidth+1)')
                    expect(page.locator('#portfolio tr').last.locator('td').first).to_contain_text('P171767')
                    expect(page.locator('#rows tr').first.locator('td').first).to_contain_text('essential health')
                page.locator('#cutoff').fill('2025-08-06')
                expect(page.locator('#portfolio-status')).to_contain_text('2025-08-06')
                page.get_by_role('button',name='Inspect P171767',exact=True).click()
                expect(page.locator('#report option[value=D40036776]')).to_have_count(0)
                assert not errors,errors
                page.close();print(label,'delivery analysis passed')
            browser.close()
    finally:server.shutdown();server.server_close();t.join()
if __name__=='__main__':main()
