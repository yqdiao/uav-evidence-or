"""Hold deployment candidates fixed. Evaluate effect of root and branch pricing."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import multiprocessing, json, statistics, time
import campaign, engine, pricing, large_lbbd
from compile_tasks import local

def run(dest,source):
    a=json.loads(source.read_bytes())
    data=dict(train_sha256=engine.digest(source.read_bytes()),workers=3,cases=[])
    with ProcessPoolExecutor(max_workers=3,mp_context=multiprocessing.get_context('spawn')) as pool:
        for c in a['cases']:
            pts=[local(g) for g in c['nodes']]
            variants=[]
            for name,nodes in [('seed_local',0),('root_price',1),('branch_price',5)]:
                tic=time.perf_counter()
                patterns=[]
                for q in c['patterns']:
                    z=q['z']
                    rec=campaign.records(pool,pts,z,a['winds'],dict(a['options'],nodes=nodes))
                    summary=campaign.condense(rec,z)
                    if nodes==5 and max(abs(x-y) for x,y in zip(q['loss'],summary['loss']))>1e-7:raise AssertionError('not reproducible')
                    patterns.append({k:v for k,v in summary.items() if k in ('z','lb','status','loss','stats')})
                metrics=[campaign.choose(patterns,a['winds'],lam) for lam in campaign.LAMBDAS]
                variants.append(dict(name=name,nodes=nodes,seconds=time.perf_counter()-tic,
                    patterns=patterns,policies=metrics))
            data['cases'].append(dict(seed=c['seed'],n=c['n'],variants=variants))
            campaign.write(dest.with_suffix('.partial'),data)
            print(c['seed'],c['n'],[round(t['policies'][1]['ub'],6) for t in variants],flush=True)
    dest.with_suffix('.partial').replace(dest)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=campaign.OUT)
    args=p.parse_args()
    run(args.out/'ablation.json',args.out/'training.json')
