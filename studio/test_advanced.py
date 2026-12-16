"""Exercise the live entry with a limited home budget or replay a full study cell."""
import argparse
import parallel_fleet as pf,large_lbbd
from field_data import OUT,read
from verify_frontier import close
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=42);p.add_argument('--n',type=int,default=20)
    p.add_argument('--full',action='store_true');p.add_argument('--workers',type=int,default=4)
    a=p.parse_args();c=pf.instance(a.seed,a.n)
    if not a.full:c['winds']=[dict(w,p=1/3) for w in c['winds'][:3]]
    d=large_lbbd.solve_fleet(c,advanced='full' if a.full else 'quick',workers=a.workers,limit=None if a.full else 2)
    assert d['result']['ub']<=d['first_result']['ub']+1e-8 and d['result']['lb']>=d['first_result']['lb']-1e-8
    if a.full:
        ref=next(x for x in read(OUT/'frozen.json')['cases'] if x['seed']==a.seed and x['n']==a.n)
        assert ref['sha']==d['sha']
        for k in ['lb','ub']:close(d['result'][k],ref['policies'][1][k])
    print('PASS',a.n,a.seed,len(d['passes']),d['result'])
