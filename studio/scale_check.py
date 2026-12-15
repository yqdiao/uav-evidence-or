"""Match duty-LBBD with finite-master archive. Compact extensive MILP on one seed."""
import argparse,json,time
import campaign, large_lbbd, compact
from compile_tasks import local
from engine import digest
from paper_solver import instance,canonical_hash

def run(path,seconds=30):
    src=path/'training.json'
    a=json.loads(src.read_bytes())
    records=[]
    dest=path/'scale_check.json'
    for case in a['cases']:
        if case['seed']!=42:continue
        n=case['n']
        pts=[local(g) for g in case['nodes']]
        winds=a['winds']
        r=large_lbbd.solve(pts,winds)
        expected=case['policies'][1]
        if max(abs(r[k]-expected[k]) for k in ('lb','ub'))>1e-6:raise ArithmeticError('master mismatch')
        print(n,r['lb'],r['ub'],r['seconds'],flush=True)
        record=dict(n=n,seed=42,lbbd={k:v for k,v in r.items() if k not in ('best','cuts')},cuts=len(r['cuts']))
        if n<=20:
            m=compact.solve(pts,winds,seconds=seconds)
            if m['status'] in ('INFEASIBLE','ERROR'):raise ArithmeticError('compact contradiction')
            if m['lb'] is not None and m['lb']>r['ub']+1.e-5:raise ArithmeticError('crossed lower bound')
            if m['ub'] is not None and m['ub']<r['lb']-1.e-5:raise ArithmeticError('crossed upper bound')
            record['milp']={k:v for k,v in m.items() if k!='best'}
            print(n,record['milp'],flush=True)
        records.append(record)
        campaign.write(dest,dict(train_sha256=digest(src.read_bytes()),seconds=seconds,rows=records))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=campaign.Path,default=campaign.OUT)
    p.add_argument('--seconds',type=int,default=30)
    a=p.parse_args()
    run(a.out,a.seconds)
