"""Separate follow-up. Never pool these values with the primary experiment."""
from anytime import *
from concurrent.futures import ProcessPoolExecutor
def run(seed):
    for rep in [1,2]:
        path=ROOT/f'repair_{seed}_{rep}.json.gz'
        if path.exists():continue
        x=solve(dict(seed=seed,n=100,mode='repair5',seconds=300,lam=.5))
        x.update(repeat=rep);save(path,x)
        print(time.strftime('%T'),path.name,x['policy']['gap'],flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(4) as pool:list(pool.map(run,SEEDS))
