"""Paired timings on held-out layout seeds. Run python3 -B studio/paper6_timing.py."""
import sys, tempfile, subprocess, json, time, os, signal, csv
from pathlib import Path
import race,parallel_fleet as pf,campaign as run
from mixed_master import score
OUT=Path(__file__).parent/'paper6'
SEEDS=(3109,4253,5521,6827,7919)
METHODS=('full','point','plain','milp','warm','mipstart')
S=6
def case(n,seed):
    c=pf.instance(42,max(n,10))
    c.update(n=n,seed=seed,pts=[run.local(g) for g in run.points(seed)[0][:n]])
    return c
def execute():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('method',nargs='?');p.add_argument('--seed',type=int);p.add_argument('--n',type=int)
    p.add_argument('--work',type=Path);p.add_argument('--seconds',type=float);p.add_argument('--threads',type=int)
    p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    if a.work:
        race.task(a.method,case(a.n,a.seed),a.seconds,a.threads,a.work)
        return
    a.out.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for n in [20,30,50,100]:
            c=case(n,seed)
            shift=(SEEDS.index(seed)+[20,30,50,100].index(n))%6
            for method in METHODS[shift:]+METHODS[:shift]:
                path=a.out/f'{method}_{seed}_{n}.json'
                if path.exists():
                    r=json.loads(path.read_text())
                    assert r['sha']==pf.canonical_hash(c) and r['budget']==S
                    continue
                with tempfile.TemporaryDirectory() as td:
                    f=Path(td)/'record.json'
                    with subprocess.Popen([sys.executable,'-B',__file__,method,'--n',str(n),'--seed',str(seed),'--work',str(f),'--threads','4','--seconds',str(S)],stdout=subprocess.PIPE,text=True,start_new_session=True) as child:
                        assert child.stdout.readline().strip()=='READY'
                        tic=time.monotonic()
                        try:child.wait(timeout=S+1)
                        except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                        wall=time.monotonic()-tic
                        assert child.returncode in (0,-signal.SIGKILL)
                        r=json.loads(f.read_text()) if f.exists() else {}
                        if not r or r['end']>S:
                            r=r.get('start',dict(status='TIMEOUT',ub=None,lb=0.))
                        if r.get('ub') is not None:
                            vals=[pf.bp.verify(c['pts'],c['bases'],r['z'],c['kinds'],w,s) for w,s in zip(c['winds'],r['plans'],strict=True)]
                            assert abs(score(vals,[w['p'] for w in c['winds']],.9,.5)['value']-r['ub'])<1e-6
                        run.write(path,dict(r,budget=S,sha=pf.canonical_hash(c),method=method,n=n,seed=seed,wall=wall))
                        print(seed,n,method,r['status'],r.get('ub'),flush=True)
if __name__=='__main__':execute()
