"""Exact policy breakpoints from pre-cutoff data, then evaluate frozen contenders."""
import json,subprocess,tempfile,argparse,itertools,math
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import campaign as run,frontier_cds as cds,external_eval as ext,fleet_exact as dp,fleet
import numpy as np
from check_solution import tail_cvar
from report import table
from statistics import mean
OUT=cds.OUT
ALPHAS=(.8,.9,.95,.975,.99)
LAM=(0.,.1,.25,.5,1.,2.,5.,10.)
def read(p):return json.loads(p.read_bytes())
def uv(w):return np.array([[r['u'],r['v']] for r in w])
def prob(w):return np.array([r['p'] for r in w])
def metrics(loss,w,alpha):
    assert len(loss)==len(w)
    p=prob(w)
    assert abs(p.sum()-1)<1e-8 and min(p)>=0
    return float(p@loss),float(tail_cvar(loss,p,alpha))
def compute(bin,train,seed,year,wind,subsets):
    pts=[run.local(g) for g in run.points(seed)[0][:10]]
    values=dp.oracle(bin,pts,train,wind,subsets)
    assert all(0<=v<1e20 for r in values for v in r['loss'])
    print('test',year,seed,len(wind),len(values),flush=True)
    return dict(year=year,seed=seed,plans=[dict(z=r['z'],loss=r['loss']) for r in values])
def worker(job):return compute(*job)
def schedule(folder):
    tr=read(ext.OUT/'rolling_train.json')
    records=[];picks=[]
    for c in tr['cases']:
        y=c['year'];wind=tr['folds'][str(y)]['train']
        chosen=set()
        for j,m in fleet.DESIGNS:
            ps=sorted([p for p in c['patterns'] if len(p['z'])==m and max(p['z'])<j],key=lambda x:x['z'])
            for alpha in ALPHAS:
                costs=[metrics(p['loss'],wind,alpha) for p in ps]
                neutral=min(range(len(ps)),key=lambda k:(costs[k][0],k))
                e0,t0=costs[neutral]
                edges=[max(0.,(e-e0)/(t0-t)) for e,t in costs if t<t0-1e-10]
                for lam in LAM:
                    k=min(range(len(ps)),key=lambda k:(costs[k][0]+lam*costs[k][1],k))
                    e,t=costs[k]
                    z0,z=[ps[i]['z'] for i in [neutral,k]]
                    chosen.update((tuple(z0),tuple(z)))
                    records.append(dict(year=y,seed=c['seed'],j=j,m=m,alpha=alpha,lam=lam,neutral=z0,z=z,
                        changed=z!=z0,train_mean=e,train_tail=t,train_de=e-e0,train_dt=t-t0,
                        threshold=min(edges) if edges else None))
        picks.append(dict(year=y,seed=c['seed'],zs=sorted(chosen)))
    run.write(folder/'fit.json',dict(picks=picks,records=records))
def evaluate(folder):
    schedule(folder)
    tr=read(ext.OUT/'rolling_train.json')
    fit=read(folder/'fit.json')
    ho=read(ext.OUT/'rolling_hold.json')
    with tempfile.TemporaryDirectory() as d:
        binary=Path(d)/'oracle'
        subprocess.run(['c++','-O3','-std=c++17',str(Path(__file__).with_name('fleet_oracle.cpp')),'-o',str(binary)],check=True)
        with ProcessPoolExecutor(max_workers=3) as pool:
            out=dict(source=ext.nw.sha(folder/'fit.json'))
            for name in ['archive','cds']:
                jobs=[]
                for r in fit['picks']:
                    if name=='cds' and r['year']!=2026:continue
                    wind=ho['folds'][str(r['year'])]['test'] if name=='archive' else read(folder/'cds.json')['winds']
                    jobs.append((binary,tr['bases'],r['seed'],r['year'],wind,r['zs']))
                out[name]=list(pool.map(worker,jobs))
                run.write(folder/'outcomes.json',out)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    evaluate(a.parse_args().out)
