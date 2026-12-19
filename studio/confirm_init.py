from phase_run import pf,case,save,read,NEW,SEEDS2
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'confirm'
from cooperative import LAYOUT6 as SEEDS,LAYOUT4
if __name__=='__main__':
    assert not set(SEEDS)&set((*NEW,*LAYOUT4,*SEEDS2))
    ROOT.mkdir(exist_ok=True)
    with pf.pool(9) as pool:
        for seed in SEEDS:
            c=case(100,seed);f=ROOT/f'base_{seed}.json.gz'
            if f.exists():
                assert read(f)['sha']==pf.canonical_hash(c)
                continue
            r=pf.solve(c,pool,log=True)
            assert len(r['batches'])==24 and r['result']['ub'] is not None
            save(f,r)
