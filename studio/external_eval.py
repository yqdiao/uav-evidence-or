"""Prospective-in-time, retrospective-in-availability external storms for frozen choices."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
import argparse,itertools,math,json,multiprocessing
import new_wind as nw,campaign as run,engine
from check_solution import tail_cvar
from compile_tasks import local

OUT=nw.BASE.parent
URL='https://archive-api.open-meteo.com/v1/archive?latitude=22.25&longitude=113.5&start_date=2026-07-02&end_date=2026-09-02&hourly=wind_speed_10m,wind_direction_10m&wind_speed_unit=ms&timezone=GMT&models=era5&cell_selection=nearest&elevation=nan'
def winds():
    path=nw.BASE/'openmeteo.json'
    meta=json.loads(path.read_bytes());data=meta['hourly']
    if (meta['latitude'],meta['longitude'],meta['utc_offset_seconds'])!=(22.25,113.5,0):raise ValueError('grid mismatch')
    if meta['hourly_units']['wind_speed_10m']!='m/s' or meta['hourly_units']['wind_direction_10m']!='°':raise ValueError('units')
    times=data['time']
    assert len(set(times))==len(times)==len(data['wind_speed_10m'])==len(data['wind_direction_10m'])
    rows=[];stats=[];seen=set()
    for e in nw.events():
        r=e['closest'];sid=r['SID']
        assert sid not in {v['storm_id'] for v in engine.wind}
        t=nw.stamp(r['ISO_TIME'])+timedelta(hours=6)
        assert t>nw.datetime.fromisoformat(run.T0)
        vals=[]
        for i in range(25):
            when=(t+timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M')
            if when in seen:raise ValueError('overlapping windows')
            seen.add(when)
            ix=times.index(when)
            s=data['wind_speed_10m'][ix];d=data['wind_direction_10m'][ix]
            if s is None or d is None or not (0<=s<=100 and 0<=d<=360):raise ValueError('invalid input')
            if s>10:continue
            v=math.radians(d)
            vals.append(dict(sid=sid,utc=when+'Z',u=-s*math.sin(v),v=-s*math.cos(v),speed=s,direction=d))
        stats.append(dict(sid=sid,name=r['NAME'],km=e['km'],kept=len(vals),excluded=25-len(vals)))
        rows.extend(vals)
    assert len(set(v['sid'] for v in rows))==len(stats)==5
    for r in rows:r['p']=1/len(rows)
    return dict(source=URL,sha256=nw.sha(path),freeze=nw.sha(nw.BASE/'freeze.json'),storms=stats,winds=rows)
def compare_cds(folder):
    meta=winds();rows=[]
    for e in nw.events():
        r=e['closest'];sid=r['SID']
        t=nw.stamp(r['ISO_TIME'])+timedelta(hours=6)
        f=nw.BASE/(sid+'.nc')
        if not f.is_file():continue
        data=nw.extract(f,t)
        sel={v['utc']:v for v in meta['winds'] if v['sid']==sid}
        err=[];flips=0
        for h in data['hours']:
            key=h['utc'][:16]+'Z'
            flips+=int((math.hypot(h['u'],h['v'])<=10)!=(key in sel))
            if key in sel:err.append(math.dist([sel[key]['u'],sel[key]['v']],[h['u'],h['v']]))
        rows.append(dict(sid=sid,mean_error=sum(err)/len(err),max_error=max(err),threshold_flips=flips,**data))
    run.write(folder/'cds_check.json',rows)
    print([(r['sid'],r['max_error'],r['threshold_flips']) for r in rows])
def score(loss,wind):
    result={}
    for sid in ['pool']+sorted({w['sid'] for w in wind}):
        x=[v for v,w in zip(loss,wind) if sid=='pool' or w['sid']==sid]
        result[sid]=dict(mean=sum(x)/len(x),cvar=tail_cvar(x,[1/len(x)]*len(x),.9))
    return result
def evaluate(folder=OUT,workers=3):
    folder.mkdir(exist_ok=True,parents=True)
    src=run.OUT/'training.json'
    old=json.loads(src.read_bytes())
    assert nw.sha(src)=='8c7a80767a07746c2244c78cd1ace58c9b0045685fa03974f855b8d0808c29a5'
    data=dict(train_sha256=nw.sha(src),cases=[],**winds())
    path=folder/'external.json'
    with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        for c in old['cases']:
            pts=[local(g) for g in c['nodes']]
            cases=[]
            for z in sorted({tuple(p['z']) for p in c['policies']}):
                rows=run.records(pool,pts,z,data['winds'],old['options'])
                r=run.condense(rows,list(z))
                assert r['status']=='VERIFIED'
                cases.append(dict(z=z,loss=r['loss'],routes=r['routes'],scores=score(r['loss'],data['winds'])))
            data['cases'].append(dict(n=c['n'],seed=c['seed'],plans=cases,policies=[p['z'] for p in c['policies']]))
            print(c['n'],c['seed'],len(cases),flush=True)
            run.write(path.with_suffix('.partial'),data)
    path.with_suffix('.partial').replace(path)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--cds',action='store_true')
    p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    if a.cds:compare_cds(a.out)
    else:evaluate(a.out)
