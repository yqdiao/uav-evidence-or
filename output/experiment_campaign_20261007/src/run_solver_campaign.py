"""Frozen numerical solver experiments; every run retained including timeouts."""
import argparse, copy, itertools, json, math, time
from pathlib import Path
import numpy as np
from campaign_solver import solve_instance, save_json, solve_linear
import model

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text())
def summary(r):
    return {k:v for k,v in r.items() if k not in ('incumbent','scenario_results','logs')}
def s2():
    p=read('configs/numerical_protocol.json')['s2']; rows=[]
    jobs=list(itertools.product(p['scenarios'],range(p['repetitions']),p['workers'],p['policies'],p['priorities']))
    # Fixed randomized execution order avoids systematically favoring warmed runs.
    np.random.default_rng(71007).shuffle(jobs)
    for n,(s,rep,w,policy,priority) in enumerate(jobs):
        name=f'S{s}_r{rep}_w{w}_{policy}_{priority}'
        path=ROOT/f'results/S2/{name}.json'
        if path.exists():r=json.loads(path.read_text())
        else:
            c=read('src/formal_config.json');c['winds']=read(f'data/scenarios_{s}.json')
            r=solve_instance(c,budget=p['budget'],workers=w,policy=policy,
                batch_size=p['batch_size'],priority=priority,output=path)
        rows.append(dict(run=name,scenario_count=s,repetition=rep,**summary(r)))
        save_json(ROOT/'results/S2_summary.json',rows)
        print(n+1,len(jobs),name,r['status'],r['master_calls'],round(r['seconds'],3),flush=True)

def s1():
    p=read('configs/numerical_protocol.json')['s1'];rows=[]
    for j,pbase,nt in itertools.product(p['J'],p['p'],p['target_counts']):
        name=f'J{j}_p{pbase}_I{nt}';out=ROOT/f'results/S1/{name}.json'
        c=read('src/formal_config.json');rng=np.random.default_rng(81000+100*j+10*pbase+nt)
        c.update(bases=rng.uniform([0,0],[5000,4000],(j,2)).tolist(),p=pbase,
                 targets=rng.uniform([300,300],[4700,3700],(nt,2)).tolist(),
                 service_min=[2]*nt,deadlines_min=[12]*nt,priority=[1]*nt,
                 winds=read('data/scenarios_30.json'))
        for t,n in zip(c['types'],p['type_counts']):t['count']=n
        save_json(ROOT/f'data/S1/{name}.json',c)
        if out.exists():r=json.loads(out.read_text())
        else:r=solve_instance(c,budget=p['budget'],workers=p['workers'],output=out)
        # Onto assignments for each type; all opened sites host each type.
        onto=sum((-1)**i*math.comb(pbase,i)*(pbase-i)**3 for i in range(pbase+1))
        labeled=math.comb(j,pbase)*onto**3
        counts=math.comb(j,pbase)*math.comb(2,pbase-1)**3
        rows.append(dict(run=name,J=j,p=pbase,I=nt,labeled_deployments=labeled,
                         count_configurations=counts,**summary(r)))
        save_json(ROOT/'results/S1_summary.json',rows)
        print(name,r['status'],r['absolute_gap'],round(r['seconds'],3),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('group',choices=['S1','S2']);args=a.parse_args()
    {'S1':s1,'S2':s2}[args.group]()
