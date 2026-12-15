"""Annual temporal folds. The first 4 are development backtests. 2026 uses a prior freeze."""
from pathlib import Path
import tempfile,subprocess,json,itertools,argparse
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor
import fleet,external_eval as ext,fleet_exact as dp,campaign as run,engine
from compile_tasks import local

def split(year):
    if year==2026:
        old=json.loads((run.OUT/'training.json').read_bytes())
        return dict(cutoff=old['cutoff'],stats=old['stats'],train=old['winds'],test=ext.winds()['winds'],excluded=0)
    start=str(year)+'-01-01T00:00:00+08:00'
    stats,winds=engine.scenarios(dict(storm_id='annual_fold',T0=start),30,42)
    train={engine.events[x]['storm_id'] for x in stats['train_ids']}
    test=[];out=0
    for r in engine.wind:
        if not r['catalog_event_id'].startswith(str(year)):continue
        assert r['storm_id'] not in train and datetime.fromisoformat(r['timestamp'])>=datetime.fromisoformat(start)
        if float(r['wind_speed_ms'])>10:out+=1;continue
        test.append(dict(sid=r['storm_id'],utc=r['timestamp'],u=float(r['east_ms']),v=float(r['north_ms'])))
    assert len({r['utc'] for r in test})==len(test)
    for w in test:w['p']=1/len(test)
    return dict(cutoff=start,stats=stats,train=winds,test=test,excluded=out)

def fit(job):
    binary,bases,year,seed,winds,folder=job
    pts=[local(g) for g in run.points(seed)[0][:10]]
    if year==2026:
        archived=json.loads((folder/'fleet_exact.json').read_bytes())
        old=next(c for c in archived['cases'] if c['seed']==seed)
        rr=next(c for c in json.loads((folder/'fleet.json').read_bytes())['cases'] if c['seed']==seed and c['n']==10)
        records=[dict(z=p['z'],status='VERIFIED',loss=v,lb=v) for p,v in zip(rr['patterns'],old['values'])]
    else:
        zs=sorted({z for j,m in fleet.DESIGNS for z in itertools.combinations(range(j),m)})
        records=dp.oracle(binary,pts,bases,winds,zs)
    policies=[]
    for j,m in fleet.DESIGNS:
        rec=sorted([p for p in records if max(p['z'])<j and len(p['z'])==m],key=lambda x:x['z'])
        policies.append(dict(j=j,m=m,policies=[run.choose(rec,winds,k) for k in run.LAMBDAS]))
    return dict(year=year,seed=seed,decisions=policies,patterns=[dict(z=p['z'],loss=p['loss']) for p in records])

def test(job):
    binary,bases,c,winds=job
    pts=[local(g) for g in run.points(c['seed'])[0][:10]]
    zs=sorted({tuple(p['z']) for d in c['decisions'] for p in d['policies']})
    plans=dp.oracle(binary,pts,bases,winds,zs)
    return dict(year=c['year'],seed=c['seed'],plans=[dict(z=p['z'],loss=p['loss'],scores=ext.score(p['loss'],winds)) for p in plans])

def execute(folder=fleet.OUT):
    bases=fleet.candidates()[0];years=list(range(2022,2027))
    folds={y:split(y) for y in years}
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/'oracle'
        subprocess.run(['c++','-std=c++17','-O3',str(Path(__file__).with_name('fleet_oracle.cpp')),'-o',str(binary)],check=True)
        with ProcessPoolExecutor(max_workers=2) as pool:
            result=dict(bases=bases,folds={y:{k:v for k,v in f.items() if k not in ('test','excluded')} for y,f in folds.items()},cases=[])
            for c in pool.map(fit,[(binary,bases,y,s,folds[y]['train'],folder) for y in years for s in run.SEEDS]):
                result['cases'].append(c)
                print('fit',c['year'],c['seed'],flush=True)
            path=folder/'rolling_train.json'
            run.write(path,result)
            out=dict(source_hash=engine.digest(path.read_bytes()),folds={y:dict(test=f['test'],excluded=f['excluded']) for y,f in folds.items()},cases=[])
            for c in pool.map(test,[(binary,bases,c,folds[c['year']]['test']) for c in result['cases']]):
                out['cases'].append(c)
                print('test',c['year'],c['seed'],flush=True)
            run.write(folder/'rolling_hold.json',out)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=fleet.OUT)
    execute(p.parse_args().out)
