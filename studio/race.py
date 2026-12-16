"""Cold comparisons. Inputs/imports and common library compilation precede the clock."""
import os,time,argparse,sys,subprocess,tempfile,json,signal
from pathlib import Path
import parallel_fleet as pf
import fleet_arc
from mixed_master import Master
from campaign import SEEDS,write
OUT=Path(__file__).resolve().parent/'advances'
def case(n,seed):
    return pf.instance(seed,n)
def task(method,c,seconds,threads,file):
    if method=='mipstart':
        from fleet_warm import trial
        trial(c,seconds,threads,file)
    elif method=='milp':
        print('READY',flush=True)
        t=time.monotonic();x=fleet_arc.solve(c,seconds*.90,threads)
        x.update(end=time.monotonic()-t)
        write(file,x)
    else:
        from race_lbbd import compare
        compare(method,c,seconds,threads,file)
def start(method,n,seed,seconds,threads):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'out.json'
        cmd=[sys.executable,'-B',__file__,method,'--seed',str(seed),'--n',str(n),'--seconds',str(seconds),'--threads',str(threads),'--work',str(path)]
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True,start_new_session=True)
        try:
            if p.stdout.readline().strip()!='READY':raise RuntimeError('startup')
            tic=time.monotonic()
            try:p.wait(timeout=seconds+1.)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL);p.wait()
            if p.returncode not in (0,-signal.SIGKILL):raise RuntimeError(p.returncode)
            wall=time.monotonic()-tic
            v=json.loads(path.read_bytes()) if path.exists() else {}
            if method=='mipstart' and v and v['end']>seconds:
                return dict(v['start'],wall=wall,late={k:v[k] for k in ('status','ub','lb','end')})
            if not v or v['end']>seconds:
                return dict(status='TIMEOUT' if not v else 'LATE',lb=0.,ub=None,wall=wall,late=v)
            return dict(v,wall=wall)
        finally:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait()
def execute(methods,seconds,threads,folder=OUT):
    folder.mkdir(parents=True,exist_ok=True)
    for n in (20,30,50,100):
        for j,seed in enumerate(SEEDS):
            for method in methods[j%len(methods):]+methods[:j%len(methods)]:
                dest=folder/f'race_{method}_{seed}_{n}.json'
                if dest.exists():
                    x=json.loads(dest.read_bytes())
                    assert x['seconds']==seconds and x['threads']==threads and x['sha']==pf.canonical_hash(case(n,seed))
                    continue
                v=start(method,n,seed,seconds,threads)
                write(dest,dict(v,method=method,n=n,seed=seed,seconds=seconds,threads=threads,sha=pf.canonical_hash(case(n,seed))))
                print(method,n,seed,v['status'],v['lb'],v['ub'],round(v['wall'],2),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('methods',nargs='+')
    p.add_argument('--seed',type=int);p.add_argument('--n',type=int);p.add_argument('--seconds',type=float,default=6)
    p.add_argument('--threads',type=int,default=4);p.add_argument('--work',type=Path);p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    if a.work:task(a.methods[0],case(a.n,a.seed),a.seconds,a.threads,a.work)
    else:execute(a.methods,a.seconds,a.threads,a.out)
