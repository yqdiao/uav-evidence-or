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
    assert count==6200
    p.goto(url+'fleet?seed=42&n=20&risk=0')
    p.wait_for_selector('#save:enabled')
    assert p.input_value('#seed')=='42' and p.input_value('#size')=='20'
    p.goto(url)
    p.wait_for_selector('a.fleetLink')
    print('root width',p.evaluate('document.documentElement.scrollWidth'),flush=True)
    assert not remote and not errors,(remote,errors)
    print('OK',count)
    browser.close()
