"""Three rotated repeats on 10 and 20 targets. Compare time AND final status."""
import argparse,json,time
import campaign,compact,large_lbbd,engine
from compile_tasks import local

def run(folder,seconds=30):
    src=folder/'training.json'
    grid=json.loads(src.read_bytes())
    dest=folder/'paired_scale.json'
    data=dict(train_sha256=engine.digest(src.read_bytes()),limit=seconds,repetitions=3,rows=[])
    for n in (10,20):
        c=next(x for x in grid['cases'] if x['n']==n and x['seed']==42)
        ref=c['policies'][1]
        pts=[local(g) for g in c['nodes']]
        for rep in range(3):
            for i in range(3):
                method=('arc_milp','price1','price2')[(i+rep)%3]
                tic=time.perf_counter()
                if method=='arc_milp':
                    result=compact.solve(pts,grid['winds'],seconds=seconds)
                else:
                    result=large_lbbd.solve(pts,grid['winds'],workers=int(method[-1]))
                wall=time.perf_counter()-tic
                if result['status'] in ('INFEASIBLE','ERROR'):raise ArithmeticError('unexpected status')
                if result['lb'] is not None and result['lb']>ref['ub']+1e-6:raise ArithmeticError('lb')
                if result['ub'] is not None and result['ub']<ref['lb']-1e-6:raise ArithmeticError('ub')
                if method!='arc_milp':
                    if max(abs(result[k]-ref[k]) for k in ('lb','ub'))>1e-6:raise ArithmeticError('bounds drift')
                record=dict(seed=42,n=n,rep=rep,method=method,status=result['status'],wall_s=wall,
                    lb=result['lb'],ub=result['ub'],within_nominal_budget=wall<=seconds)
                data['rows'].append(record)
                campaign.write(dest.with_suffix('.partial'),data)
                print(n,rep,method,result['status'],wall,flush=True)
    dest.with_suffix('.partial').replace(dest)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=campaign.Path,default=campaign.OUT)
    args=ap.parse_args()
    run(args.out)
