"""Public read-only corpus view and bounded offline recomputation."""
import json
from pathlib import Path
import engine, geo_policy

ROOT=Path(__file__).resolve().parent
def evidence():
    labels=geo_policy.labels()
    return [dict(r,event=e['event_id'],state=labels[r['id']]['state'],first=labels[r['id']]['first'],
        second=labels[r['id']]['second']) for e in engine.events.values() for r in engine.retrieve(e)]

def rerun(args):
    import campaign, large_lbbd
    n,seed,lam=(args[k] for k in ('n','seed','lam'))
    if type(n)!=int or n not in campaign.SIZES or type(seed)!=int or seed not in campaign.SEEDS or type(lam) not in (float,int) or lam not in campaign.LAMBDAS:
        raise ValueError('outside experiment grid')
    points=[campaign.local(g) for g in campaign.points(seed)[0][:n]]
    _,w=campaign.train_wind()
    strength=(360 if args.get('iterations')==360 else 120) if args.get('strong') is True else 0
    result=large_lbbd.solve(points,w,lam=lam,options=dict(campaign.OPTIONS,strength=strength))
    result['strength']=strength
    return dict(result,n=n,seed=seed,lam=lam,winds=w,points=points)

def audit():
    import verify_lab
    folder=ROOT/'results'
    geo_policy.labels.cache_clear()
    geo_policy.network.cache_clear()
    counts=verify_lab.verify_archive(folder)
    import extension_check
    summary=json.loads((ROOT/'extension'/'summary.json').read_bytes())
    extended=extension_check.validate(include_matched=summary.get('cold_source')=='matched')
    if extended!=summary['stats']:raise ValueError('stale summary')
    for rel,expected in summary['checksums'].items():
        path=(ROOT/'extension'/rel).resolve()
        if not path.is_relative_to((ROOT/'extension').resolve()) or engine.digest(path.read_bytes())!=expected:
            raise ValueError('archive changed')
    import verify_blocks
    rows=verify_blocks.verify(ROOT/'extension')
    import verify_frontier,verify_parallel
    return dict(counts,parallel=verify_parallel.quick(),frontier=verify_frontier.quick(),storm_rows=rows,extension=extended,extension_hashes=summary['checksums'],files={p.name:engine.digest(p.read_bytes()) for p in sorted(folder.glob('*.json'))})

def frontier_solve(args):
    import price_trials as trials, exact_price, verify_frontier as vf
    ix,j=args['ix'],args['j']
    if type(ix)!=int or type(j)!=int or not 0<=ix<34 or not 0<=j<30:raise ValueError('outside archive')
    vf.quick()
    trials.init()
    r=next(x for i,x in enumerate(trials.generate()) if i==ix*30+j)
    if r['seed']!=42 or r['j']!=j:raise ValueError('index mismatch')
    result=trials.solve(r)
    return dict(result,points=trials.nodes[42],bases=trials.bases[:4],wind=trials.wind[j])

def fleet_solve(args):
    import campaign,parallel_fleet as pf,large_lbbd,parallel_risk as risk
    seed,n,cap,ix=[args[k] for k in ('seed','n','cap','ix')]
    if any(type(v)!=int for v in (seed,n,cap,ix)) or seed not in campaign.SEEDS or n not in campaign.SIZES or cap not in (0,1) or ix not in range(len(risk.GRID)):
        raise ValueError('outside fleet grid')
    lam,rho=risk.GRID[ix]
    return large_lbbd.solve_fleet(pf.instance(seed,n,cap=cap),workers=3,lam=lam,radius=rho,limit=2,polish=0,full=False,mode='limited')
