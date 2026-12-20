"""Ensure online replay and diagnostics stay attached to the right run."""
from pathlib import Path
import json,gzip,itertools
from html.parser import HTMLParser
base=Path(__file__).resolve().parent
web=base.parents[1]/'docs/map'
class Page(HTMLParser):
    inside=False
    data=''
    def handle_starttag(self,name,attrs):
        if name=='script' and dict(attrs).get('id')=='rows': self.inside=True
    def handle_endtag(self,name):
        if name=='script':self.inside=False
    def handle_data(self,data):
        if self.inside:self.data+=data
def key(r):
    return (r['mode'],r['limit'],r['rep'],r['sha'])
def readrows(rr):
    out={}
    for r in rr:
        k=key(r)
        assert k not in out
        out[k]=r
    return out
def run():
    page=Page()
    page.feed((web/'joint-results.html').read_text())
    report=readrows(json.loads(page.data))
    runs=readrows(r for r in map(json.loads,gzip.open(base/'records.jsonl.gz','rt')) if 'proofEvents' in r)
    routes=readrows(json.loads((web/'joint-routes.json').read_text()))
    index={r['id']:r for r in map(json.loads,(base/'proof_index.jsonl').read_text().splitlines())}
    assert (web/'joint-layouts.json').read_bytes()==(base/'cases.json').read_bytes()
    assert (web/'reserve-layouts.json').read_bytes()==(base/'hold/cases.json').read_bytes()
    assert (web/'reserve.js').read_bytes()==(base/'reserve.js').read_bytes()
    assert (web/'joint.wasm').read_bytes()==(base/'kernel.wasm').read_bytes()
    layouts=json.loads((base/'cases.json').read_text())['cases']
    required=set(itertools.product(('joint','staticJ','deficit'),(15,60,120),(1,2,3),[s['sha'] for s in layouts]))
    assert len(runs)==len(index)==len(required)==216 and runs.keys()==report.keys()==routes.keys()==required
    for k,r in runs.items():
        p=report[k]
        assert layouts[r['index']]['sha']==r['sha'] and all(r[f]==v for f,v in routes[k].items())
        item=index['-'.join(map(str,(*k[:3],r['index'])))]
        assert all(abs(p[f]-r[f])<1e-8 for f in ['index','seed','lb','ub','callback','gap','first','pdi','cpuSec'])
        assert len(p['trace'])==len(r['trace']) and len(p['history'])==len(r['history'])
        assert set(p['deletion'])==set(item['without'])
        for f,v in item['without'].items():assert abs(p['deletion'][f]-100*(r['lb']-v)/r['ub'])<1e-6
    print('PASS 216 map links, traces, route bundles and six-family deletion values')
if __name__=='__main__':run()
