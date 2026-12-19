"""Paired confirmation on unseen layouts. Never reuse old solver outputs."""
from factorial import Lane,save,SEEDS2,SIZES
from paper6_timing import case,pf
from cooperative import warm,search
from paper6_long import read
from pathlib import Path
import time,sys,hashlib
from concurrent.futures import ProcessPoolExecutor
ROOT=Path(__file__).resolve().parent/'phase'
from cooperative import NEW_SEEDS as NEW
MODES=('joint2','stage3','price3','both3')
def init():
    ROOT.mkdir(exist_ok=True)
    assert not set(NEW).intersection(SEEDS2)
    with pf.pool(9) as pool:
        for n in SIZES:
            for seed in NEW:
                f=ROOT/f'base_{seed}_{n}.json.gz'
                c=case(n,seed)
                assert len(set(map(tuple,c['pts'])))==n
                if f.exists():
                    assert read(f)['sha']==pf.canonical_hash(c)
                    continue
                x=pf.solve(c,pool,log=True)
                assert len(x['batches'])==24 and x['result']['ub'] is not None
                save(f,x)
if __name__=='__main__' and sys.argv[1]=='init':init()

def lane(k):
    from cooperative import checkpoint
    import large_lbbd
    warm()
    seed=NEW[k//4];n=SIZES[k%4]
    c,b,name,digest=checkpoint(seed,n)
    for rep in (1,2):
        shift=(k+k//4)%4
        order=MODES[shift:]+MODES[:shift]
        for m in (order if rep==1 else order[::-1]):
            f=ROOT/f'run_{seed}_{n}_{rep}_{m}.json.gz'
            if f.exists():
                assert read(f)['checksum']==digest
                continue
            print(time.strftime('%T'),f.name,flush=True)
            t=time.monotonic()
            x=large_lbbd.solve_cooperative(c,b,Lane(),300,m,.5)
            x.update(checkpoint=name,checksum=digest,repeat=rep,wall=time.monotonic()-t)
            save(f,x)
if __name__=='__main__' and sys.argv[1]=='run':
    with ProcessPoolExecutor(max_workers=12) as pool:list(pool.map(lane,range(12)))
