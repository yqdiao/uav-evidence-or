"""Out-of-development layouts. Reuse the production solver's full adaptive preset."""
import argparse,gzip,json,time
from pathlib import Path
import large_lbbd
from paper6_timing import case,SEEDS,OUT as RACE,pf
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'paper6_long'
SIZES=(20,30,50,100)
def read(path):
    with gzip.open(path,'rt') as f:return json.load(f)
def store(path,obj):
    data=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    tmp=path.with_suffix('.part')
    tmp.write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
    tmp.replace(path)
def frozen(seed,n):
    c=case(n,seed)
    rec=json.loads((RACE/f'full_{seed}_{n}.json').read_bytes())
    assert rec['sha']==pf.canonical_hash(c) and len(c['winds'])==30
    return c
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--workers',type=int,default=7)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS,choices=SEEDS)
    p.add_argument('--sizes',type=int,nargs='+',default=SIZES,choices=SIZES)
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in a.seeds:
                c=frozen(seed,n);path=a.out/f'long_{seed}_{n}.json.gz'
                if path.exists():
                    old=read(path)
                    assert old['preset']=='full' and old['sha']==pf.canonical_hash(c)
                    for a in old['passes']:
                        for h in a['extra']:
                            for r in h['rows']:
                                for t in r.get('trials',[]):
                                    if t['done'] and max(t['vis'])>t['limit']:
                                        raise ValueError(f'truncated certificate in {path}, use a fresh --out')
                    continue
                print('start',seed,n,flush=True);start=time.monotonic()
                x=large_lbbd.solve_fleet(c,workers=a.workers,executor=pool,advanced='full',log=True)
                elapsed=time.monotonic()-start
                assert len(x['batches'])==24 and x['sha']==pf.canonical_hash(c)
                q=x['result'];assert q['ub']>=q['lb']-1e-7
                x.update(preset='full',wall=elapsed,workers=a.workers)
                store(path,x);print('done',seed,n,round(elapsed,3),q['lb'],q['ub'],100*(1-q['lb']/q['ub']),flush=True)
if __name__=='__main__':main()
