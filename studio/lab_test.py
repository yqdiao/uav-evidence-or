from playwright.sync_api import sync_playwright
from pathlib import Path
import os, tempfile, json
out=Path(tempfile.gettempdir())/'wind-gis-review'
out.mkdir(exist_ok=True)
print(out,flush=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport=dict(width=1440,height=960),device_scale_factor=1)
    remote=[]
    def isolated(route):
        if not route.request.url.startswith('http://127.0.0.1:'):
            remote.append(route.request.url)
            route.abort()
        else:route.continue_()
    p.route('**/*',isolated)
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.on('console',lambda m:print(m.text[:130]) if m.type=='error' and 'Failed to load resource' not in m.text else None)
    p.goto(os.environ.get('STUDIO_URL','http://127.0.0.1:8765/')+'lab',wait_until='domcontentloaded')
    p.wait_for_selector('#numbers table')
    p.wait_for_timeout(1300)
    p.screenshot(path=out/'lab.png')
    assert p.locator('#plot button').count()==50
    p.click('#plot button:nth-child(4)')
    p.click('[data-k="0"]')
    assert p.input_value('#windIndex')=='3'
    p.select_option('#size','100')
    p.select_option('#sample','2025-14')
    assert p.locator('#plot button').count()==25
    p.select_option('#sample','train')
    assert p.locator('#plot button').count()==30
    p.select_option('#size','10')
    p.click('#compute')
    p.wait_for_selector('#confirmation button',timeout=40000)
    print(p.inner_text('#confirmation'))
    with p.expect_download() as save:p.click('#confirmation button')
    d=json.load(open(save.value.path()))
    assert d['strength']==120
    for budget in ('0','360'):
        p.select_option('#strength',budget)
        p.click('#compute')
        p.wait_for_selector('#compute:not([disabled])',timeout=40000)
        with p.expect_download() as other:p.click('#confirmation button')
        new=json.load(open(other.value.path()))
        assert new['strength']==int(budget) and abs(new['ub']-d['ub'])<1e-7
        assert (new['lb']<=d['lb']+1e-7 if budget=='0' else new['lb']+1e-7>=d['lb'])
    assert d['lam']==0 and d['n']==10 and len(d['best']['plans'])==30
    with p.expect_download() as file:p.click('#csv')
    assert len(file.value.path().read_text().splitlines())==26
    p.click('[data-tab="scaleup"]')
    p.wait_for_selector('#numbers2 table')
    assert p.locator('#bars button').count()==125
    assert p.inner_text('#change')=='驻机改变'
    assert p.locator('#resourceTable table').count()==2
    p.wait_for_timeout(700)
    p.screenshot(path=out/'expansion.png')
    p.select_option('#weather',index=1)
    p.click('#after')
    assert p.input_value('#hour')=='1'
    p.click('[data-mode="0"]')
    with p.expect_download() as pair:p.click('#savePair')
    pairdata=json.load(open(pair.value.path()))
    assert len(pairdata['winds'])==25 and len(pairdata['homes'])==8
    p.select_option('#n2','100')
    for k in range(6):
        p.select_option('#design',str(k))
        assert p.locator('#bars button').count()==25
    p.click('[data-tab="frontier"]')
    p.wait_for_selector('#heat button')
    assert p.locator('#heat button').count()==40
    assert '122' in p.inner_text('#riskNote')
    p.screenshot(path=out/'frontier.png')
    p.click('[data-risk="39"]')
    assert '17' in p.inner_text('#pairDetail')
    p.click('#rerunDuty')
    p.wait_for_selector('#dutyDownload',timeout=40000)
    with p.expect_download() as solved:p.click('#dutyDownload')
    case=json.load(open(solved.value.path()))
    assert len(case['plan'])==3 and abs(case['ub']-case['reference'])<2.e-7
    p.click('[data-tab="parallel"]')
    p.wait_for_selector('#fleetBars button')
    assert p.locator('#fleetBars button').count()==5 and p.locator('#fleetRows tbody tr').count()==6
    assert '14.93%' in p.inner_text('#fleetStats')
    p.evaluate('window.scrollTo(0,0)')
    p.screenshot(path=out/'parallel.png')
    p.click('[data-seed="73"]')
    p.select_option('#fleetCap','0')
    p.select_option('#fleetSize','20')
    p.select_option('#fleetRisk','3')
    assert '12 个候选' in p.inner_text('#fleetNote')
    p.click('#fleetRun')
    p.wait_for_selector('#fleetSave',timeout=60000)
    with p.expect_download() as solved:p.click('#fleetSave')
    a=json.load(open(solved.value.path()))
    assert a['instance']['seed']==73 and a['risk']==[.9,.5,.025] and len(a['trace'])==2
    assert all(len(b)==30 for b in a['batches']) and a['result']['lb']<=a['result']['ub']
    p.click('[data-tab="speed"]')
    p.wait_for_selector('#bench table')
    assert p.locator('#extra table').first.locator('tbody tr').count()==2
    p.click('#verify')
    p.wait_for_selector('#saveAudit',timeout=60000)
    with p.expect_download() as output:p.click('#saveAudit')
    audit=json.load(open(output.value.path()))
    assert audit['plans']==3650 and audit['storm_rows']==792 and audit['extension']['matched']==15
    assert audit['parallel']['training']==18000 and audit['parallel']['dp']==3600
    assert audit['frontier']['exact']==1224
    assert audit['extension']['iteration_pairs']==2250
    p.screenshot(path=out/'performance.png')
    p.click('[data-tab="evidence"]')
    p.select_option('#state','review')
    assert '171' in p.inner_text('#total')
    p.click('#forward')
    p.select_option('#state','A')
    p.fill('#keyword','十六浦')
    assert p.locator('.record').count()>0
    p.screenshot(path=out/'evidence.png')
    p.click('[data-tab="history"]')
    p.check('#empty')
    assert p.locator('#hRows tbody tr').count()==65
    p.click('[data-tab="decision"]')
    p.set_viewport_size(dict(width=390,height=844))
    p.select_option('#size','20')
    p.wait_for_timeout(600)
    p.screenshot(path=out/'mobile-lab.png')
    for tab in ('decision','scaleup','frontier','parallel','speed','evidence','history'):
        p.click('[data-tab="'+tab+'"]')
        p.wait_for_selector('#'+tab)
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),tab
    p.set_viewport_size(dict(width=1440,height=900))
    p.click('a[href="/?event=2017-08"]')
    p.wait_for_selector('#plans .routeCard',timeout=30000)
    p.click('#evidenceBtn')
    assert '双轮' in p.inner_text('#summary')
    p.click('#close')
    p.click('#labLink')
    p.wait_for_selector('#numbers table')
    assert not remote,remote
    assert not errors,errors
    print('PASS research lab')
    browser.close()
