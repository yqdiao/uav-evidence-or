"""Run a geographically linked, retrospective simulation and audit it against the extensive form."""
from pathlib import Path
from datetime import datetime, timezone
import time, csv, json, argparse
from engine import events,scenarios,ROOT,digest,DEMO
from compile_tasks import compile_event
from paper_solver import instance,solve,canonical_hash,SRC
import model

def experiment(e,n,seed,alpha,lam,battery,p,source='archive'):
    started=time.monotonic()
    stats,winds=scenarios(e,n,seed)
    if source=='diagnosed':
        import geo_policy
        audit=geo_policy.compile_event(e)
    else:
        audit=compile_event(e)
    if source=='paper':
        audit['tasks']=[]
    if source=='roads':
        audit['tasks']=[t for t in audit['tasks'] if t['rule']=='street_vertex']
    points=DEMO if source=='paper' else [t['xy'] for t in audit['tasks']]
    names=[] if source=='paper' else [t['name'] for t in audit['tasks']]
    result=None
    if not points:status='NO_ADMITTED_TARGET'
    elif not winds:status='NO_TRAINING_WIND'
    elif len(points)>5:status='SIZE_LIMIT'
    else:
        c=instance(points,winds,alpha,lam,battery,p)
        result=solve(c)
        status=result['certificate']['status']
        result['certificate']['evidence_sha256']=canonical_hash(audit)
    files=[Path(__file__),Path(__file__).with_name('engine.py'),Path(__file__).with_name('compile_tasks.py'),
           Path(__file__).with_name('paper_solver.py')]+[SRC/f for f in ('lbbd.py','model.py','structural_cuts.py','p0_benders.py','check_solution.py')]
    if source=='diagnosed':
        files.extend([Path(geo_policy.__file__),geo_policy.NETWORK,geo_policy.diagnose.OUT,
            ROOT/'typhoon_wind_pipeline/data/targets.csv'])
    hashes={str(f.resolve().relative_to(ROOT)):digest(f.read_bytes()) for f in files}
    return dict(event=e,mode='M-cache' if source=='diagnosed' else 'R',source=source,params=dict(n=n,seed=seed,alpha=alpha,lam=lam,battery=battery,p=p),
        stats=stats,winds=winds,count=audit['scanned'],records=audit['records'],usage=[],places=names,result=result,
        created=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,engine=canonical_hash(hashes),
        modules=hashes,scope='历史条件仿真，非完整需求，非实飞指令',audit=audit,status=status)

def crosscheck(result):
    c=result['instance']
    if len(c['targets'])>4:raise ValueError('Extensive form guard')
    mdl,meta=model.build(c)
    if not meta['complete']:raise ValueError('route cap')
    other=model.solve_highs(mdl,seconds=60)
    cert=result['certificate']
    if cert['status']=='INFEASIBLE':
        if not other['infeasible']:raise ArithmeticError('Feasibility mismatch')
        return None
    if not other['optimal'] or cert['status']!='OPTIMAL_TOL':raise ArithmeticError('Missing certificate')
    if not cert['lb']-2e-6<=other['objective']<=cert['ub']+2e-6:raise ArithmeticError('Bound mismatch')
    from check_solution import check
    check(c,model.decode(c,meta,other))
    return other['objective']

def batch(folder):
    folder.mkdir(exist_ok=True,parents=True)
    rows=[]
    for e in events.values():
        data=experiment(e,6,42,.9,.5,90,2)
        audit=data['audit']
        result=data['result']
        check=crosscheck(result) if result else None
        cert=result['certificate'] if result else {}
        if result:
            (folder/(e['event_id']+'.json')).write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
        row=dict(event=e['event_id'],storm_id=e['storm_id'],name=e['traditional'],cutoff=e['T0'],scanned=audit['scanned'],
            tasks=len(data['places']),labels='|'.join(data['places']),road_count=sum(t['rule']=='street_vertex' for t in audit['tasks']),
            review=sum(h['status']=='review' for h in audit['findings']),status=data['status'],
            lb=cert.get('lb'),ub=cert.get('ub'),gap=cert.get('gap'),extensive=check,instance=cert.get('instance_sha256'))
        rows.append(row)
        if result:print(row['event'],row['labels'],row['status'],row['ub'],check,flush=True)
    with (folder/'summary.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader();writer.writerows(rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--batch',type=Path)
    parser.add_argument('--event',choices=events,default='2017-08')
    parser.add_argument('--source',choices=['archive','roads','paper','diagnosed'],default='archive')
    parser.add_argument('--p',type=int,choices=[1,2],default=2)
    parser.add_argument('--n',type=int,choices=[3,6,12,30,150],default=6)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    if args.batch:batch(args.batch)
    else:
        data=experiment(events[args.event],args.n,42,.9,.5,90,args.p,args.source)
        if args.check and data['result']:data['extensive']=crosscheck(data['result'])
        print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
