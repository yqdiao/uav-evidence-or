import json,sys,webbrowser,threading,urllib.error
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from engine import ROOT,events,geo,config,run
from check_key import check
from compile_tasks import index
from urllib.parse import parse_qs,urlsplit
STATIC=ROOT/'studio'
files={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/leaflet.js':('vendor/leaflet.js','text/javascript'),'/leaflet.css':('vendor/leaflet.css','text/css')}
files.update({'/lab':('lab.html','text/html'),'/lab.css':('lab.css','text/css'),'/lab.js':('lab.js','text/javascript')})
for name in ('training','holdout','benchmark','history','scale_check','diagnoses','exact_ten','ablation','sensitivity','paired_scale'):
    files['/results/'+name+'.json']=('results/'+name+'.json','application/json')
for name in ('summary','tight','fleet','fleet_hold','external','fleet_exact','rolling_train','rolling_hold'):
    files['/extension/'+name+'.json']=('extension/'+name+'.json','application/json')
for name in ('bounds','iterations','storm_blocks','comparison','rolling','exact','milp'):
    files['/extension/'+name+'.csv']=('extension/'+name+'.csv','text/csv')
files['/frontier.js']=('frontier.js','text/javascript')
files['/frontier/summary.json']=('frontier/summary.json','application/json')
for name in ('sweep','scale','final','refined','tightened','capacity','shift','tail_hours','storms','exact','sensitivity'):
    files['/frontier/'+name+'.csv']=('frontier/'+name+'.csv','text/csv')
files['/extension.js']=('extension.js','text/javascript')
files['/basemap.json']=('macau/basemap.json','application/json')
files['/basemap.js']=('basemap.js','text/javascript')
for name in ('policies','bounds'):
    files['/parallel/'+name+'.csv']=('parallel/'+name+'.csv','text/csv')
files['/parallel.js']=('parallel.js','text/javascript')
files['/parallel/summary.json']=('parallel/summary.json','application/json')
files.update({'/fleet':('field.html','text/html'),'/field.js':('field.js','text/javascript'),'/field.css':('field.css','text/css')})
for name in ('frozen.json','field.json','bounds.csv','shift.csv','timing.csv','storms.csv'):
    files['/advances/'+name]=('advances/'+name,'application/json' if name.endswith('.json') else 'text/csv')
for name,mime in [('mission.js','text/javascript'),('map_cases.json','application/json'),
                  ('mission_windows.csv','text/csv'),('paper6_long/bounds.csv','text/csv'),('paper6_long/stages.csv','text/csv')]:
    files['/'+name]=(name,mime)
for name in ('city/map.json','city/runs.csv','city/risk.csv','photos.json','photos.js'):
    files['/'+name]=(name,{'json':'application/json','csv':'text/csv','js':'text/javascript'}[name.split('.')[-1]])
files['/coop.js']=('coop.js','text/javascript')
files['/confirm/map.json']=('confirm/map.json','application/json')
files['/confirm/results.csv']=('confirm/results.csv','text/csv')
files['/adaptive/map.json']=('adaptive/map.json','application/json')
files['/adaptive/results.csv']=('adaptive/results.csv','text/csv')
files['/phase/map.json']=('phase/map.json','application/json')
files['/phase/results.csv']=('phase/results.csv','text/csv')
for name in ('index.html','map/view.js','map/style.css','map/buildings.json','map/ground.json','map/cases.json','map/photos.json',
             'map/reserve.js','map/reserve-layouts.json',
             'map/joint-layouts.json','map/joint-routes.json','map/joint_solver.js','map/joint-results.html',
             'map/deficit-routes.json','map/deficit.json','map/deficit_solver.js','map/deficit-results.html','map/held.json','map/joint.json','map/portfolio.json','map/elite.json','map/audit.json','map/solver_audit.js','map/highs.js'):
    files['/scene/'+name]=('../docs/'+name,{'json':'application/json','html':'text/html','css':'text/css','js':'text/javascript'}[name.split('.')[-1]])
for item in (STATIC.parent/'docs/map/deployments').glob('*.json'):
    files['/scene/map/deployments/'+item.name]=('../docs/map/deployments/'+item.name,'application/json')
files['/scene/map/solver.js']=('../docs/map/solver.js','text/javascript')
files['/scene/map/joint.wasm']=('../docs/map/joint.wasm','application/wasm')
files['/scene/map/deficit.wasm']=('../docs/map/deficit.wasm','application/wasm')
files['/scene/map/kernel.wasm']=('../docs/map/kernel.wasm','application/wasm')
files['/scene/map/highs.wasm']=('../docs/map/highs.wasm','application/wasm')
guard=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,code=200,mime='application/json'):
        data=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime if mime=='application/wasm' else mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)
    def valid(self):
        return self.headers.get('Host')==host and self.headers.get('Origin',url)==url
    def do_GET(self):
        if not self.valid():return self.reply({},403)
        if self.path in ('/matched-results','/phase-results','/adaptive-results','/repair-results','/confirm-results'):
            import csv
            path=STATIC/('confirm/results.csv' if self.path=='/confirm-results' else 'adaptive/repair.csv' if self.path=='/repair-results' else 'adaptive/results.csv' if self.path=='/adaptive-results' else 'phase/results.csv' if self.path=='/phase-results' else 'factorial/results.csv')
            return self.reply(list(csv.DictReader(path.open())) if path.exists() else [])
        if self.path=='/evidence':
            from lab_api import evidence
            return self.reply(evidence())
        if urlsplit(self.path).path=='/':return self.reply((STATIC/'index.html').read_bytes(),200,'text/html')
        if urlsplit(self.path).path=='/fleet':return self.reply((STATIC/'field.html').read_bytes(),200,'text/html')
        # Accept both map entry URLs with strategy, replay and seed parameters.
        if urlsplit(self.path).path in ('/scene/', '/scene/index.html'):
            return self.reply((STATIC.parent/'docs/index.html').read_bytes(),200,'text/html')
        # Resolve versioned map assets only through the explicit file registry.
        asset = urlsplit(self.path).path
        if asset.startswith('/scene/map/') and asset in files:
            name,mime=files[asset]
            if not (STATIC/name).is_file():
                return self.reply({},404)
            return self.reply((STATIC/name).read_bytes(),200,mime)
        if self.path in files:
            name,mime=files[self.path]
            return self.reply((STATIC/name).read_bytes(),200,mime)
        if self.path.startswith('/places?'):
            q=parse_qs(urlsplit(self.path).query).get('q',[''])[0].strip().casefold()
            if not 2<=len(q)<=70:return self.reply([])
            matches=[g for g in index() if any(q in a.casefold() for a in g['aliases'])]
            matches.sort(key=lambda g:(q not in [a.casefold() for a in g['aliases']],g['kind']!='road',g['name']))
            return self.reply(matches[:12])
        if self.path=='/meta':
            return self.reply(dict(events=list(events.values()),geo=geo,configured=bool(config()[0])))
        self.reply({},404)
    def do_POST(self):
        if not self.valid() or self.headers.get('Content-Type')!='application/json' or self.path not in ('/cooperate','/mission-preview','/mission-run','/run','/check','/link','/rerun','/verify','/fleet-solve','/frontier-solve'):return self.reply({},403)
        exclusive=self.path!="/mission-preview"
        if exclusive and not guard.acquire(False):return self.reply({'error':'已有实验在执行'},409)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<10000:raise ValueError()
            args=json.loads(self.rfile.read(size))
            if self.path=='/cooperate':
                import cooperative
                if (type(args.get('seconds')) is not int or args['seconds'] not in cooperative.INTERACTIVE_SECONDS
                    or args.get('mode') not in cooperative.INTERACTIVE_MODES
                    or args.get('lam') not in (0,.5) or args.get('seed') not in (*cooperative.LAYOUT6,*cooperative.LAYOUT4,*cooperative.NEW_SEEDS,*cooperative.SEEDS,*cooperative.pf.run.SEEDS)
                    or ((args['seed'] in (*cooperative.LAYOUT6,*cooperative.LAYOUT4) or args['mode'] in ('ref6','search6')) and args.get('n')!=100) or args.get('n') not in cooperative.SIZES):return self.reply(dict(error='参数无效'),400)
                self.send_response(200)
                self.send_header('Content-Type','application/x-ndjson')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                def emit(item):
                    self.wfile.write((json.dumps(item,allow_nan=False)+'\n').encode())
                    self.wfile.flush()
                try:emit(dict(type='done',result=cooperative.run(args,emit)))
                except (BrokenPipeError,ConnectionResetError):pass
                except Exception as ex:
                    import traceback
                    traceback.print_exc()
                    emit(dict(type='error',reason=type(ex).__name__))
                return
            if self.path in ('/mission-preview','/mission-run'):
                import mission
                try:
                    return self.reply((mission.preview if self.path=='/mission-preview' else mission.run)(args))
                except mission.Invalid as err:return self.reply({'error':str(err)},400)
            if self.path=='/fleet-solve':
                from lab_api import fleet_solve
                return self.reply(fleet_solve(args))
            if self.path=='/frontier-solve':
                from lab_api import frontier_solve
                return self.reply(frontier_solve(args))
            if self.path=='/verify':
                from lab_api import audit
                try:return self.reply(audit())
                except Exception:return self.reply(dict(error='校验失败，请核对数据版本或运行 verify_lab.py 查看失败项。'),409)
            if self.path=='/rerun':
                from lab_api import rerun
                return self.reply(rerun(args))
            if self.path=='/check':return self.reply(dict(message=check()))
            if self.path=='/link':
                from engine import solve
                data=self.server.last
                if not data or 'audit' in data or data['created']!=args['created']:return self.reply({'error':'实验已切换，请重新运行'},409)
                pts=[args['mapping'][p] for p in data['places']]
                if not 1<=len(pts)<=4 or any(len(p)!=2 or any(type(x) not in (int,float) or not -10000<=x<=10000 for x in p) for p in pts) or len(set(map(tuple,pts)))!=len(pts) or not data['winds']:raise ValueError()
                pars=data['params']
                result=solve(pts,data['winds'],pars['alpha'],pars['lam'],pars['battery'])
                return self.reply(dict(data,params=dict(pars,mapping=args['mapping']),source='linked',result=result))
            data=run(**args)
            self.server.last=data
            self.reply(data)
        except urllib.error.HTTPError as ex:self.reply({'error':'DeepSeek HTTP '+str(ex.code)},502)
        except Exception as ex:self.reply({'error':'请检查输入、网络或返回格式 · '+type(ex).__name__},400)
        finally:
            if exclusive:guard.release()
if __name__=='__main__':
    port=int(sys.argv[sys.argv.index('--port')+1]) if '--port' in sys.argv else 8765
    host='127.0.0.1:'+str(port)
    url='http://'+host
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.last=None
    print(url,flush=True)
    if '--map' in sys.argv:webbrowser.open(url+'/fleet')
    elif '--open' in sys.argv:webbrowser.open(url)
    server.serve_forever()
