"""Frozen paired experiments. Fit and holdout are deliberately separate commands."""
import argparse, collections, itertools, json, math, multiprocessing, os, time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
import numpy as np
import engine, geo_policy, pricing, paper_solver
from check_solution import tail_cvar
from p0_benders import canonical_hash
from compile_tasks import local

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'
T0='2025-10-18T00:00:00+08:00'
SIZES=(10,20,30,50,100)
SEEDS=(42,1729,2026,73,911)
LAMBDAS=(0.,.5)
OPTIONS=dict(nodes=5,iterations=6,retain=True)
ALPHA=.9
BATTERY=90
HELD=('2025-13','2025-14')
def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
    tmp.replace(path)

def points(seed):
    seen=set();nodes=[]
    for g in geo_policy.network()['intersections']:
        pt=tuple(local(g))
        if pt in seen or max(math.dist(b,pt) for b in engine.BASES)>3500:continue
        seen.add(pt);nodes.append(g)
    rng=np.random.Generator(np.random.PCG64(seed))
    return [nodes[i] for i in rng.choice(len(nodes),100,replace=False)],len(nodes)

def train_wind():
    stats,winds=engine.scenarios(dict(engine.events[HELD[0]],T0=T0),30,42)
    ids={engine.events[h]['storm_id'] for h in HELD}
    train={engine.events[h]['storm_id'] for h in stats['train_ids']}
    if train&ids or any(datetime.fromisoformat(engine.events[k]['wind_end_utc'])>=datetime.fromisoformat(T0)
                        for k in stats['train_ids']):raise AssertionError('training leakage')
    stats.update(distinct_storm_ids=len(train),excluded=stats['total']-stats['inside'])
    return stats,winds

def holdout():
    test=[r for r in engine.wind if r['in_archive_holdout']=='True']
    if set(r['catalog_event_id'] for r in test)!=set(HELD):raise ValueError('holdout ids')
    if any(datetime.fromisoformat(r['timestamp'])<=datetime.fromisoformat(T0) for r in test):raise ValueError('time')
    keep=[r for r in test if float(r['wind_speed_ms'])<=10]
    if not keep:raise ValueError('no admissible holdout')
    return [dict(u=float(r['east_ms']),v=float(r['north_ms']),p=1/len(keep),source=r) for r in keep],len(test)-len(keep)

def risk(values,winds,lam):
    if not values or len(values)!=len(winds):raise ValueError('incomplete evaluation')
    p=[w['p'] for w in winds]
    if min(p)<=0 or abs(sum(p)-1)>1.e-9:raise ValueError('probability')
    d=engine.risk([dict(loss=v) for v in values],winds,ALPHA,lam)
    if abs(d['cvar']-tail_cvar(values,p,ALPHA))>1.e-7:raise ArithmeticError('CVaR')
    return d

def records(pool,pts,z,winds,options,battery=BATTERY):
    jobs=[(pts,z,w,battery,options) for w in winds]
    return list(pool.map(pricing.solve,jobs,chunksize=2))

def condense(rows,z):
    if any(r['status']=='INFEASIBLE' for r in rows):
        return dict(z=z,status='INFEASIBLE',failed=[i for i,r in enumerate(rows) if r['status']=='INFEASIBLE'])
    return dict(z=z,status='VERIFIED',loss=[r['ub'] for r in rows],lb=[r['lb'] for r in rows],
        seed_loss=[r['seed_loss'] for r in rows],stats=dict(sum((collections.Counter(r['stats']) for r in rows),collections.Counter())),
        routes=[[[q['drone'],q['targets']] for q in r['plan']['routes']] for r in rows],
        elapsed_worker_s=sum(r['seconds'] for r in rows),example_trace=rows[0]['trace'])

def choose(patterns,winds,lam):
    viable=[(i,r) for i,r in enumerate(patterns) if r['status']=='VERIFIED']
    if not viable:return dict(status='INFEASIBLE')
    vals=[(risk(r['loss'],winds,lam)['value'],i) for i,r in viable]
    lb=min(risk(r['lb'],winds,lam)['value'] for _,r in viable)
    ub,i=min(vals)
    if lb>ub+1e-7:raise ArithmeticError('invalid gap')
    return dict(index=i,z=patterns[i]['z'],lam=lam,lb=lb,ub=ub,relative_gap=(ub-lb)/ub if ub else 0.,
        status='FEASIBLE_LIMIT' if ub-lb>1.e-6 else 'OPTIMAL_TOL',**risk(patterns[i]['loss'],winds,lam))

def train_case(pool,seed,n,wind,options=OPTIONS):
    start=time.perf_counter()
    nodes,pop=points(seed)
    pts=[local(r) for r in nodes[:n]]
    patterns=[]
    for z in itertools.combinations(range(3),2):
        rec=records(pool,pts,z,wind,options)
        patterns.append(condense(rec,z))
    policies=[choose(patterns,wind,lam) for lam in LAMBDAS]
    if any('index' not in p for p in policies):raise RuntimeError('infeasible controlled instance')
    return dict(seed=seed,n=n,nodes=nodes[:n],population=pop,patterns=patterns,policies=policies,
        seconds=time.perf_counter()-start)

def fit(pool,dest,workers):
    stats,w=train_wind()
    result=dict(stats=stats,winds=w,cutoff=T0,sizes=SIZES,seeds=SEEDS,alpha=ALPHA,battery=BATTERY,
        bases=engine.BASES,options=OPTIONS,workers=workers,network=engine.digest(geo_policy.NETWORK.read_bytes()),
        cases=[])
    for s,n in itertools.product(SEEDS,SIZES):
        case=train_case(pool,s,n,w)
        result['cases'].append(case)
        print('training',s,n,round(case['seconds'],2),[p['z'] for p in case['policies']],flush=True)
        write(dest.with_suffix('.partial'),result)
    dest.with_suffix('.partial').replace(dest)

def evaluate(pool,src,dest):
    data=json.loads(src.read_bytes())
    check=engine.digest(src.read_bytes())
    if data['cutoff']!=T0 or data['options']!=OPTIONS or data['alpha']!=ALPHA or data['battery']!=BATTERY:
        raise ValueError('protocol changed')
    test,excluded=holdout()
    res=dict(train_sha256=check,winds=test,excluded=excluded,cases=[])
    for case in data['cases']:
        start=time.perf_counter()
        pts=[local(g) for g in case['nodes']]
        pairs=[];outcomes=[]
        frozen=case['policies']
        for z in sorted(set(tuple(p['z']) for p in frozen)):
            pairs.append(condense(records(pool,pts,z,test,data['options']),list(z)))
        for p in frozen:
            r=next(r for r in pairs if r['z']==p['z'])
            outcome=dict(z=p['z'],lam=p['lam'],status=r['status'])
            if r['status']=='VERIFIED':
                outcome['all']=risk(r['loss'],test,p['lam'])
                for h in HELD:
                    losses=[v for v,w in zip(r['loss'],test) if w['source']['catalog_event_id']==h]
                    if losses:outcome[h]=risk(losses,[dict(p=1/len(losses))]*len(losses),p['lam'])
            outcomes.append(outcome)
        res['cases'].append(dict(seed=case['seed'],n=case['n'],patterns=pairs,policies=outcomes,
            seconds=time.perf_counter()-start))
        print('holdout',case['seed'],case['n'],[r['status'] for r in outcomes],flush=True)
        write(dest.with_suffix('.partial'),res)
    if check!=engine.digest(src.read_bytes()):raise RuntimeError('training archive changed')
    dest.with_suffix('.partial').replace(dest)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',choices=['fit','holdout','all'])
    ap.add_argument('--workers',type=int,default=3,choices=range(1,9))
    ap.add_argument('--out',type=Path,default=OUT)
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    train=args.out/'training.json'
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        if args.stage in ('fit','all'):fit(pool,train,args.workers)
        if args.stage in ('holdout','all'):evaluate(pool,train,args.out/'holdout.json')

if __name__=='__main__':main()
