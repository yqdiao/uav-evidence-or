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
    url=os.environ.get('STUDIO_URL','http://127.0.0.1:8765/')
    p.goto(url+'fleet',wait_until='domcontentloaded')
    p.wait_for_timeout(1100)
    print(p.inner_text('#loading'),p.inner_text('#stats'),errors,flush=True)
    p.evaluate('seek(end*.36)')
    p.screenshot(path=out/'field.png')
    p.wait_for_selector('#save:enabled')
    assert p.input_value('#seed')=='911' and p.input_value('#size')=='30'
    p.click('#routes button:first-child')
    assert p.locator('.craft').count()==1
    p.click('#reset')
    p.click('#play')
    p.wait_for_timeout(250)
    p.click('#play')
    p.click('#next')
    p.check('#late')
    p.check('#eta')
    p.click('[data-risk="0"]')
    p.select_option('#size','100')
    p.select_option('#seed','2026')
    p.select_option('#sample','all')
    assert p.locator('#wind option').count()==125
    p.click('#prev')
    assert p.input_value('#wind')=='124'
    p.select_option('#sample',index=2)
    assert p.locator('#wind option').count()==25
    with p.expect_download() as save:p.click('#save')
    d=json.load(open(save.value.path()))
    assert len(d['features'])==107
    p.uncheck('#eta')
    p.set_viewport_size({'width':390,'height':844})
    p.wait_for_timeout(450)
    p.screenshot(path=out/'field-mobile.png')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    count=p.evaluate("""()=>{
      let count=0
      for(const a of f.cases)for(const b of a.policies){
        const x=h.results.find(y=>y.n===a.n&&y.seed===a.seed&&y.z.join()===b.z.join())
        for(const [winds,plans,values] of [[f.winds,b.plans,b.loss],[h.winds,x.plans,x.loss]]){
          plans.forEach((p,i)=>{
           if(Math.abs(objective(materialize(a,b,winds[i],p))-values[i])>1e-7)throw Error('loss')
           count++
          })
        }
      }
      return count
    }""")
    assert count==12400
    p.goto(url+'fleet?seed=42&n=20&risk=0')
    p.wait_for_selector('#save:enabled')
    assert p.input_value('#seed')=='42' and p.input_value('#size')=='20'
    p.select_option('#seed','4253')
    p.click('[data-risk="1"]')
    assert p.locator('#curve svg').count()==1
    p.click('#experiment')
    p.wait_for_selector('#analyze:enabled')
    assert p.locator('.evidence').count()==2
    p.select_option('#channel','M')
    p.wait_for_selector('#items details')
    p.wait_for_selector('#analyze:enabled')
    p.screenshot(path=out/'mobile-preview.png')
    # Tests never accept a paid dialog. Run M only on a complete cache.
    if '0 次新请求' not in p.inner_text('#bill'):
        p.select_option('#channel','archive')
        p.wait_for_selector('#analyze:enabled')
    p.click('#analyze')
    p.wait_for_selector('#download:visible',timeout=45000)
    assert p.locator('.accepted').count()==2
    with p.expect_download() as save:p.click('#download')
    data=json.load(open(save.value.path()))
    assert len(data['trace'])==24 and data['estimate']==0 and len(data['winds'])==6
    print('result',data['mode'],data['status'],[(x['z'],x['lb'],x['ub']) for x in data['case']['policies']])
    p.set_viewport_size({'width':1440,'height':960})
    p.screenshot(path=out/'diagnosis.png')
    p.click('#analyze')
    p.click('#next')
    p.click('[data-risk="0"]')
    assert p.locator('#wind option').count()==6
    p.wait_for_timeout(400)
    p.screenshot(path=out/'mission.png')
    with p.expect_download() as save:p.click('#save')
    geo=json.load(open(save.value.path()))
    assert sum(bool(v['properties'].get('evidence')) for v in geo['features'])==2
    p.click('#inspect')
    p.select_option('#channel','archive')
    p.wait_for_selector('#analyze:enabled')
    p.select_option('#storm','2017-01')
    p.wait_for_function("document.querySelector('#notice').textContent.includes('截止')")
    print('first event',p.inner_text('#notice'))
    assert p.is_disabled('#analyze')
    p.select_option('#storm','2017-02')
    p.select_option('#scenarios','30')
    p.wait_for_function("document.querySelector('#items').textContent.includes('请求 30 个情景，实际生成 25 个')")
    assert p.is_disabled('#analyze')
    with p.expect_download() as save:p.click('.coverage button')
    cov=json.load(open(save.value.path()))
    assert cov['target_hours']==25 and cov['training']['train_ids']==['2017-01'] and not cov['documents']
    p.select_option('#scenarios','6')
    p.select_option('#storm','2022-04')
    p.wait_for_selector('#analyze:enabled')
    p.click('#analyze')
    p.wait_for_selector('#download:visible',timeout=45000)
    assert '最短往返' in p.inner_text('#items')
    assert p.inner_text('#analyze')=='返回设置'
    p.click('#dismiss')
    p.click('#restore')
    assert p.locator('#wind option').count()==30
    p.goto(url)
    p.wait_for_selector('a.fleetLink')
    print('root width',p.evaluate('document.documentElement.scrollWidth'),flush=True)
    assert not remote and not errors,(remote,errors)
    print('OK',count)
    browser.close()
