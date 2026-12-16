"""Sequential equal-wall comparisons on one shared, precompiled worker pool."""
from pathlib import Path
import time,json,tempfile,argparse
from race import OUT,case,SEEDS,pf,write,start
from race_lbbd import prepare,compare

def execute(folder=OUT,seconds=6,threads=4,methods=('full','point','plain'),seeds=SEEDS):
    with pf.pool(threads) as pool:
        assert all(f.result() for f in [pool.submit(prepare) for _ in range(threads)])
        for n in (20,30,50,100):
            for j,seed in enumerate(seeds):
                c=case(n,seed)
                for method in methods[j%len(methods):]+methods[:j%len(methods)]:
                    dest=folder/f'race_{method}_{seed}_{n}.json'
                    if dest.exists():
                        d=json.loads(dest.read_bytes())
                        assert d['sha']==pf.canonical_hash(c) and d['seconds']==seconds and d['threads']==threads
                        continue
                    if method in ('milp','mipstart'):
                        v=start(method,n,seed,seconds,threads)
                    else:
                        with tempfile.TemporaryDirectory() as d:
                            f=Path(d)/'snap.json'
                            tic=time.monotonic()
                            compare(method,c,seconds,threads,f,pool)
                            v=json.loads(f.read_bytes()) if f.exists() else dict(status='TIMEOUT',lb=0.,ub=None)
                            v['wall']=time.monotonic()-tic
                    write(dest,dict(v,method=method,n=n,seed=seed,seconds=seconds,threads=threads,sha=pf.canonical_hash(c)))
                    print(method,n,seed,v['status'],v['lb'],v['ub'],round(v['wall'],2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--seconds',type=float,default=6)
    p.add_argument('--methods',nargs='+',default=['full','point','plain']);p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    execute(a.out,a.seconds,4,a.methods,a.seeds)
