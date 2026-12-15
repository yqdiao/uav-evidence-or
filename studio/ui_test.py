from playwright.sync_api import sync_playwright
import json
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport={'width':1400,'height':920})
    p.on('pageerror',lambda e:print('ERROR',e))
    p.goto('http://127.0.0.1:8765',wait_until='domcontentloaded')
    p.wait_for_selector('#chosen',timeout=6000)
    p.select_option('#scenario','2')
    print(p.inner_text('#wind'),p.inner_text('#plans'))
    p.locator('#map').click(position={'x':350,'y':220})
    p.click('#apply')
    p.wait_for_function("document.getElementById('warning').textContent.includes('点选')",timeout=4000)
    p.wait_for_timeout(1200)
    print('loaded tiles',p.locator('.leaflet-tile-loaded').count())
    for id in ['gis','save']:
        with p.expect_download() as download:p.click('#'+id)
        result=json.load(open(download.value.path()))
        print(id,len(result.get('features',[])),result.get('source'))
    p.screenshot(path='../tmp/studio.png')
    browser.close()
