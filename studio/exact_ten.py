"""Independent small-grid DP oracle. Compiles one temporary C++17 executable."""
import json, math, subprocess, tempfile, random, itertools, time
from pathlib import Path
import campaign as run, engine, verify_lab
from model import arc
from paper_solver import instance
from compile_tasks import local

def solve(binary,pts,winds,bat=90):
    c=instance(pts,winds,.9,.5,bat,2)
    n=len(pts)
    if not 1<=n<=11:raise ValueError('DP scale guard')
    v=pts+engine.BASES
    lines=[' '.join(map(str,[n,.8*bat/5]+[arc(a,b,w,c) for a in v for b in v])) for w in c['winds']]
    stdout=subprocess.run([str(binary)],input='\n'.join(lines)+'\n',text=True,capture_output=True,check=True).stdout
    rows=stdout.splitlines()
    assert len(rows)==len(winds)*3
    patterns=[]
    for ix,z in enumerate(itertools.combinations(range(3),2)):
        loss=[];orders=[]
        for r in rows[ix::3]:
            a,b,cost,*s=r.split()
            assert (int(a),int(b))==z
            if cost=='inf':break
            loss.append(float(cost))
            route=[]
            for k in range(2):
                l=int(s[0])
                for node in map(int,s[1:l+1]):
                    if node<0:route.append([k,[]])
                    route[-1][1].append(abs(node)-1)
                s=s[l+1:]
            assert not s
            orders.append(route)
        if len(loss)==len(winds):
            if bat==90:verify_lab.verify_plan(pts,z,orders,winds,loss,.5)
            patterns.append(dict(z=z,loss=loss,routes=orders,lb=loss,status='VERIFIED'))
        else:patterns.append(dict(z=z,status='INFEASIBLE'))
    return patterns

def oracle(binary):
    rng=random.Random(734)
    for j in range(48):
        n=1+j%5
        pts=[[rng.randrange(100,2650),rng.randrange(100,3300)] for _ in range(n)]
        wind=dict(u=rng.randrange(-8,9),v=rng.randrange(-4,5),p=1.)
        bat=rng.choice([20,35,60,90])
        for p in solve(binary,pts,[wind],bat):
            truth=engine.recourse(p['z'],pts,wind,bat)
            if not truth:assert p['status']=='INFEASIBLE'
            else:assert abs(p['loss'][0]-truth['loss'])<1e-8

def run_all(binary,folder):
    oracle(binary)
    src=folder/'training.json'
    train=json.loads(src.read_bytes())
    result=dict(train_sha256=engine.digest(src.read_bytes()),oracle_checks=144,cases=[])
    for c in train['cases']:
        if c['n']!=10:continue
        tic=time.perf_counter()
        pts=[local(g) for g in c['nodes']]
        records=solve(binary,pts,train['winds'])
        for a,b in zip(c['patterns'],records):
            assert all(lo-1.e-7<=q<=hi+1.e-7 for lo,q,hi in zip(a['lb'],b['loss'],a['loss']))
        policies=[run.choose(records,train['winds'],lam) for lam in run.LAMBDAS]
        sample=dict(seed=c['seed'],patterns=records,policies=policies,seconds=time.perf_counter()-tic)
        result['cases'].append(sample)
        print(c['seed'],sample['seconds'],[(p['z'],p['ub'],q['ub']) for p,q in zip(policies,c['policies'])],flush=True)
    # Lock all exact decisions before calling evaluation.
    test,_=run.holdout()
    for c in result['cases']:
        pts=[local(g) for g in run.points(c['seed'])[0][:10]]
        patterns=solve(binary,pts,test)
        c['holdout']=[]
        for p in c['policies']:
            entry=patterns[p['index']]
            c['holdout'].append(dict(z=p['z'],**run.risk(entry['loss'],test,p['lam'])))
        c['held_patterns']=patterns
    run.write(folder/'exact_ten.json',result)

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=run.OUT)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        exe=Path(folder)/'subset'
        subprocess.run(['c++','-std=c++17','-O3',str(Path(__file__).with_name('duty_dp.cpp')),'-o',str(exe)],check=True)
        run_all(exe,args.out)
