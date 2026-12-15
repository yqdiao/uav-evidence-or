"""Reoptimize unrestricted coverage prices and makespan multipliers.
Keep dual witnesses for subsequent one-pass lower-bound checks.
"""
import argparse,time
from pathlib import Path
import numpy as np
from concurrent.futures import ProcessPoolExecutor
import branch_fleet as bf,price_large as pl,mixed_study as mix,campaign as run
from risk_path import OUT,read
from report import table
ROUNDS=240
def arrays(r):
    n=r['n'];z=pl.m['patterns'][r['ix']];w=pl.wind[r['j']]
    d=np.ascontiguousarray([mix.matrix(pl.pts[n],[pl.m['bases'][j] for j in z[:3]],w,k)[0] for k in (0,0,z[-1])])
    ok=np.ascontiguousarray([D[n+h,:n]+D[:n,n+h]<=limit+1.e-9 for h,(D,limit) in enumerate(zip(d,[14.4,14.4,9.6 if z[-1] else 14.4]))],dtype='uint8')
    return d,ok
def work(r):
    d,ok=arrays(r);n=r['n']
    dual=np.zeros(n+3)
    v=bf.compiler().lower_mixed(n,3,d.ctypes.data,ok.ctypes.data,ROUNDS,r['ub'],dual.ctypes.data)
    assert min(dual[n:])>=0 and abs(sum(dual[n:])-.07)<1e-9 and v<r['ub']+1.e-7
    return dict(raw=v,dual=dual.tolist(),lb=max(r['lb'],v-1e-7))
def summarize(data,vals):
    newer=pl.summarize([dict(r,lb=a['lb']) for r,a in zip(data,vals,strict=True)])
    return [dict(v,first_lb=u['lb'],first_gap=u['gap']) for u,v in zip(pl.summarize(data),newer)]
def execute(folder):
    pl.init(folder);data=read(folder/'large.json')['records']
    vals=[]
    tic=time.perf_counter()
    with ProcessPoolExecutor(max_workers=4,initializer=pl.init,initargs=(folder,)) as pool:
        for a in pool.map(work,data,chunksize=3):
            vals.append(a)
            if len(vals)%300==0:print(len(vals),round(time.perf_counter()-tic,2),flush=True)
    run.write(folder/'multipliers.json',dict(rounds=ROUNDS,values=vals))
    table(folder,'tightened',summarize(data,vals))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    execute(a.parse_args().out)
