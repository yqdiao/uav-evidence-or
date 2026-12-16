"""Parallel audit by case. Partial audits do not mark an archive as verified."""
from verify_advances import *
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100])
    p.add_argument('--workers',type=int,default=5)
    p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args();cnt=collections.Counter()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in run.SEEDS:
                s=verify_case(a.out,n,seed,pool,cnt)
                print('validated',n,seed,pr.gap(s),dict(cnt),flush=True)
