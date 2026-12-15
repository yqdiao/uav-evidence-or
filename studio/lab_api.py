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
    result=large_lbbd.solve(points,w,lam=lam)
    return dict(result,n=n,seed=seed,lam=lam,winds=w,points=points)

def audit():
    import verify_lab
    folder=ROOT/'results'
    geo_policy.labels.cache_clear()
    geo_policy.network.cache_clear()
    counts=verify_lab.verify_archive(folder)
    return dict(counts,files={p.name:engine.digest(p.read_bytes()) for p in sorted(folder.glob('*.json'))})
