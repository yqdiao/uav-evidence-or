"""Verify offline stages agree with the direct application API."""
import argparse
import parallel_fleet as pf,large_lbbd
from parallel_risk import sources
from verify_parallel import close

def compare(n,seed,workers):
    archived,parts=sources(pf.OUT,seed,n)
    result=large_lbbd.solve_fleet(pf.instance(seed,n),workers=workers)
    assert result['sha']==archived['sha']
    assert result['status']==archived['status']
    for k in ('lb','ub'):
        close(result.get('first_result',result['result'])[k],archived['result'][k])
        close(result['result'][k],(parts[-1] if parts else archived)['result'][k])
    assert len(result['trace'])==24
    print('MATCH',n,seed,result['result'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100])
    p.add_argument('--seed',type=int,default=42);p.add_argument('--workers',type=int,default=6)
    a=p.parse_args()
    for n in a.sizes:compare(n,a.seed,a.workers)
