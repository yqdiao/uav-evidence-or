"""Replicate archival two-aircraft LBBD with stronger, independently checked lower bounds."""
from pathlib import Path
import argparse,time,json,itertools,multiprocessing
import campaign as run,engine,large_lbbd,verify_lab,pricing
from concurrent.futures import ProcessPoolExecutor

OUT=Path(__file__).resolve().parent/'extension'
STRENGTH=120
def execute(folder=OUT,workers=2):
    folder.mkdir(exist_ok=True,parents=True)
    src=run.OUT/'training.json'
    d=json.loads(src.read_bytes())
    dest=folder/'tight.json'
    data=dict(train_sha256=engine.digest(src.read_bytes()),rounds=STRENGTH,workers=workers,cases=[])
    with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        for case in d['cases']:
            n=case['n'];seed=case['seed']
            pts=[run.local(g) for g in case['nodes']]
            c=run.paper_solver.instance(pts,d['winds'],.9,.5,90,2)
            tic=time.perf_counter()
            opts=dict(run.OPTIONS,strength=STRENGTH)
            result=large_lbbd.decompose(c,pool,opts,.9,.5,90)
            dt=time.perf_counter()-tic
            rows=[]
            for p in case['patterns']:
                assignment=p['z']
                cuts=[q for q in result['cuts'] if q['kind']!='COVERAGE']
                from structural_cuts import eval_affine_cut
                zz=run.paper_solver.validate_first_stage(c,[int(j==a) for j in range(3) for a in assignment])
                lower=[max([0.]+[eval_affine_cut(q,zz) for q in cuts if q['scenario_id']==w['scenario_id']]) for w in c['winds']]
                if not all(a-1e-7<=b<=v+1e-7 for a,b,v in zip(p['lb'],lower,p['loss'])):raise ArithmeticError('pattern bound')
                rows.append(dict(p,lb=lower))
            policies=[run.choose(rows,d['winds'],lam) for lam in run.LAMBDAS]
            if abs(result['lb']-policies[1]['lb'])>1e-6 or abs(result['ub']-policies[1]['ub'])>1e-6:raise ArithmeticError('decomposition')
            if n==10:
                exact=json.loads((run.OUT/'exact_ten.json').read_bytes())
                ref=next(x for x in exact['cases'] if x['seed']==seed)
                for p,q in zip(rows,ref['patterns']):
                    assert all(a<=b+1e-7 for a,b in zip(p['lb'],q['loss']))
            data['cases'].append(dict(seed=seed,n=n,policies=policies,bounds=[x['lb'] for x in rows],
                lb=result['lb'],ub=result['ub'],instance=result['instance_sha256'],trace=result['trace'],seconds=dt))
            print(n,seed,round(dt,2),round(policies[1]['relative_gap'],5),flush=True)
            run.write(dest.with_suffix('.partial'),data)
    dest.with_suffix('.partial').replace(dest)

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,default=OUT)
    args=a.parse_args()
    execute(args.out)
