"""Fixed-budget incumbent postprocessing, preserving each valid lower bound."""
import numpy as np,subprocess,ctypes,tempfile,argparse,time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import price_large as pl, tighten_mixed as tm,exact_price as bp, campaign as run
from risk_path import OUT,read
from report import table
from functools import lru_cache
@lru_cache
def lib():
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'improve.so'
        subprocess.run(['c++','-std=c++17','-O3','-shared','-fPIC',str(Path(__file__).with_name('improve.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).refine
        i,p=ctypes.c_int,ctypes.c_void_p
        fn.argtypes=[i,i,p,p,i,i,p];fn.restype=ctypes.c_double
        return fn
def work(r):
    n=r['n'];i=r['ix'];j=r['j']
    z=pl.m['patterns'][i]
    d,_=tm.arrays(r)
    t=np.array([14.4,14.4,9.6 if z[-1] else 14.4])
    seq=np.zeros((3,n),dtype='int32')
    for k,v in enumerate(r['plan']):seq[k,:len(v)]=v
    steps=6 if n<=50 else 3
    cost=lib()(n,3,t.ctypes.data,d.ctypes.data,i*30+j,steps,seq.ctypes.data)
    plan=[[int(x) for x in row if x] for row in seq]
    if cost>=r['ub']-1e-10:plan=r['plan'];cost=r['ub']
    assert abs(cost-bp.verify(pl.pts[n],pl.m['bases'],z[:3],[0,0,z[-1]],pl.wind[j],plan))<1e-7
    assert cost>=r['lb']-1e-7
    return dict(n=n,ix=i,j=j,plan=plan,ub=cost)
def summary(data,v,solutions):
    first=tm.summarize(data,v)
    new=pl.summarize([dict(r,lb=u['lb'],ub=s['ub']) for r,u,s in zip(data,v,solutions,strict=True)])
    return [dict(x,first_gap=a['first_gap'],first_ub=a['ub'],dual_gap=a['gap']) for x,a in zip(new,first,strict=True)]
def execute(folder):
    pl.init(folder);data=read(folder/'large.json')['records'];v=read(folder/'multipliers.json')['values']
    answers=[];tic=time.perf_counter()
    with ProcessPoolExecutor(max_workers=4,initializer=pl.init,initargs=(folder,)) as pool:
        for a in pool.map(work,data,chunksize=3):
            answers.append(a)
            if len(answers)%300==0:print(len(answers),round(time.perf_counter()-tic,2),flush=True)
    run.write(folder/'incumbents.json',answers)
    table(folder,'refined',summary(data,v,answers))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    execute(p.parse_args().out)
