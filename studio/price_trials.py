"""Paired exact pricing checks. All combinations for a full 4-base, 3-aircraft instance."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import os,sys,argparse,json
import exact_price as bp, campaign as run,external_eval as ex,mixed_study as mix
from risk_path import read,OUT

def generate(folder=OUT):
    m=read(folder/'mixed.json')
    f=read(ex.OUT/'fleet.json');d=read(ex.OUT/'fleet_exact.json')
    for a in m['training']:
        s=a['seed']
        for z,v in zip(m['patterns'],a['loss']):
            for j in range(30) if s==42 else (0,):
                yield dict(seed=s,z=z[:3],types=[0,0,z[-1]],j=j,reference=v[j],source='mixed')
    for a in d['cases']:
        s=a['seed']
        row=next(c for c in f['cases'] if c['n']==10 and c['seed']==s)
        for size in (2,4):
            k=next(p for p in row['designs'] if p['m']==size and p['j']==(3 if size==2 else 8))['policies'][1]['index']
            # For 8/4 the index is relative to its own list.
            sub=[i for i,r in enumerate(row['patterns']) if len(r['z'])==size and max(r['z'])<(3 if size==2 else 8)]
            ix=sub[k];z=row['patterns'][ix]['z']
            for j in range(30) if s==42 else (0,):
                yield dict(seed=s,z=z,types=[0]*size,j=j,reference=a['values'][ix][j],source='fleet')
def init():
    global nodes,wind,bases
    data=read(run.OUT/'training.json')
    nodes={a['seed']:[run.local(g) for g in a['nodes']] for a in data['cases'] if a['n']==10}
    wind=data['winds'];bases=read(ex.OUT/'fleet.json')['bases']
    bp.binary()
def solve(r):
    result=bp.solve(nodes[r['seed']],bases,r['z'],r['types'],wind[r['j']])
    if abs(result['ub']-r['reference'])>2e-7 or result['status']!='OPTIMAL_TOL':raise ArithmeticError((r,result))
    return dict(**r,**result)
def execute(folder):
    tasks=list(generate(folder));results={}
    with ProcessPoolExecutor(max_workers=3,initializer=init) as pool:
        jobs={pool.submit(solve,r):k for k,r in enumerate(tasks)}
        for f in as_completed(jobs):
            results[jobs[f]]=f.result()
            if len(results)%100==0:print(len(results),len(jobs),flush=True)
    run.write(folder/'price.json',[results[i] for i in range(len(results))])
    print('verified',len(results))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    execute(p.parse_args().out)
