from playwright.sync_api import sync_playwright
import json,tempfile
from pathlib import Path
with sync_playwright() as pw:
    b=pw.chromium.launch()
    page=b.new_page(viewport={'width':1440,'height':960})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8776/fleet?seed=4253&n=30')
    page.click('#coopOpen',timeout=8000)
    page.select_option('#coTime','4')
    page.click('#coRun')
    page.wait_for_selector('.coJob',timeout=25000)
    assert page.is_disabled('#coApply')
    page.wait_for_timeout(1200)
    page.screenshot(path=str(Path(tempfile.gettempdir())/'coop-live.png'))
    page.wait_for_selector('#coApply:enabled',timeout=15000)
    print(page.inner_text('#coStatus'))
    page.click('#coApply')
    print(page.inner_text('#bounds'))
    with page.expect_download() as save:page.click('#coExport')
    x=json.load(open(save.value.path()))
    assert len(x['trace'])>1 and len(x['updates'])+1==len(x['trace'])
    for i in range(30):page.click('#next')
    page.click('#coReset')
    page.select_option('#seed','911')
    assert page.is_disabled('#coApply')
    assert not errors,errors
    b.close()
