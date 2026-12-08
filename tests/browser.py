from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import os,json
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,args=['--no-sandbox'])
    for w,h,label in [(1440,900,'desktop'),(768,1024,'tablet'),(390,844,'mobile')]:
        page=browser.new_page(viewport={'width':w,'height':h});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_content(Path('demo/index.html').read_text());expect(page.locator('#rows tr')).to_have_count(4);expect(page.locator('#mode')).to_contain_text('invented')
        if w<=500:
            page.locator('#project-select').select_option('DEMO-002');expect(page.locator('#pid')).to_have_text('DEMO-002');page.locator('#project-select').select_option('DEMO-001')
        page.locator('#cutoff').fill('2025-09-10');expect(page.locator('#rows tr')).to_have_count(0)
        page.locator('#cutoff').fill('2025-10-01');expect(page.locator('#summary')).to_contain_text('3 changed')
        page.locator('#rows button').first.click();expect(page.locator('#detail')).to_contain_text('Source page 1')
        with page.expect_download() as dl:page.locator('#export').click()
        result=json.loads(Path(dl.value.path()).read_text());assert result['rows'][0]['status']=='changed'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert not errors,errors
        Path('demo').mkdir(exist_ok=True);page.screenshot(path=f'demo/{label}.png',full_page=True);page.close();print(label,'passed')
    browser.close()
