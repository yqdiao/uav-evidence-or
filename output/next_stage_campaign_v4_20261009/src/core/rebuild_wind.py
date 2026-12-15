"""Read-only raw sources -> paired, traceable analytical CSV/JSON derivatives.

Legacy repair leaves representatives unchanged. Recommended v2 conditions the
empirical event-hour law BEFORE bootstrapping and reallocates ALL 5000 draws.
"""
import csv
import hashlib
import json
import math
import platform
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'data'
OUT=DATA/'derived/wind_v2_20260907'


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def write(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def distance(a,b,scale):
    dd=np.abs(a[:,None,1]-b[None,:,1])%360
    dd=np.minimum(dd,360-dd)/180
    return np.sqrt(((a[:,None,0]-b[None,:,0])/scale)**2+dd**2)


def scale_of(a):return max(float(np.std(a[:,0])),1e-6)


def assign(a,b):
    d=distance(a,b,scale_of(a));labels=np.argmin(d,axis=1)
    weights=np.bincount(labels,minlength=len(b))/len(a)
    return labels,weights,float(d[np.arange(len(a)),labels].mean())


def select(a,nkeep):
    # Incremental greedy forward selection, identical objective to original
    # repeated min-over-selected loop, O(nkeep * pool_size^2) time/memory O(pool^2).
    d=distance(a,a,scale_of(a))
    mean_angle=np.rad2deg(np.arctan2(np.mean(np.sin(np.deg2rad(a[:,1]))),
                                   np.mean(np.cos(np.deg2rad(a[:,1])))))%360
    first=int(np.argmin(distance(a,np.array([[a[:,0].mean(),mean_angle]]),scale_of(a))[:,0]))
    selected=[first];mins=d[:,first].copy()
    while len(selected)<nkeep:
        costs=np.minimum(mins[:,None],d).mean(axis=0)
        costs[selected]=np.inf
        j=int(np.argmin(costs));selected.append(j);mins=np.minimum(mins,d[:,j])
    return np.asarray(selected)


def scenario_row(sid,sp,di,weight,**extra):
    return dict(scenario_id=sid,wind_speed_ms=float(sp),wind_dir_met_deg=float(di),
                east_ms=float(-sp*np.sin(np.deg2rad(di))),north_ms=float(-sp*np.cos(np.deg2rad(di))),
                probability_weight=float(weight),**extra)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    source_names=['wind_observations.csv','typhoon_events.csv','holdout_events.csv','reduced_scenarios.csv']
    hashes={name:hashlib.sha256((DATA/name).read_bytes()).hexdigest() for name in source_names}
    obs=read(DATA/'wind_observations.csv');events=read(DATA/'typhoon_events.csv')
    holdids={r['storm_id'] for r in read(DATA/'holdout_events.csv')}
    maxwind=json.loads((ROOT/'formal_config.json').read_text())['operating_wind_max_ms']
    mapped=[]
    for rowno,r in enumerate(obs,2):
        timestamp=datetime.fromisoformat(r['timestamp'])
        candidates=[]
        for ev in events:
            if ev['storm_id']!=r['storm_id']:continue
            ref=datetime.fromisoformat(ev['landfall_time'] or ev['closest_approach_time'])
            if ref+timedelta(hours=6)<=timestamp<=ref+timedelta(hours=30):candidates.append((ev,ref))
        assert len(candidates)==1,(rowno,candidates)
        ev,ref=candidates[0];speed=float(r['wind_speed_ms']);direction=float(r['wind_dir_deg'])%360
        assert math.isfinite(speed) and speed>=0 and math.isfinite(direction)
        mapped.append(dict(record_id=f'obs_{rowno-2:05d}',source_csv_row=rowno,
                           catalog_event_id=ev['catalog_event_id'],storm_id=r['storm_id'],timestamp_utc=timestamp.isoformat(),
                           reference_utc=ref.isoformat(),reference_method='first_track_within_50km_proxy' if ev['landfall_time'] else 'closest_approach_proxy',
                           offset_hours=(timestamp-ref).total_seconds()/3600,split='holdout' if r['storm_id'] in holdids else 'train',
                           in_operating_domain=int(speed<=maxwind),wind_speed_ms=speed,wind_dir_met_deg=direction,
                           east_ms=-speed*math.sin(math.radians(direction)),north_ms=-speed*math.cos(math.radians(direction)),
                           source=r['source']))
    assert set(Counter(r['catalog_event_id'] for r in mapped).values())=={25}
    assert not ({r['storm_id'] for r in mapped if r['split']=='train'} & holdids)
    write('observations_with_provenance.csv',mapped)
    train=[r for r in mapped if r['split']=='train']
    hold=[r for r in mapped if r['split']=='holdout']
    conditional=[r for r in train if r['in_operating_domain']]
    a=np.array([[r['wind_speed_ms'],r['wind_dir_met_deg']] for r in train])
    legacy_idx=np.random.default_rng(42).integers(0,len(a),size=5000)
    legacy_draws=a[legacy_idx]
    pool_idx=np.random.default_rng(42).choice(5000,size=800,replace=False)
    old=read(DATA/'reduced_scenarios.csv')
    reps=np.array([[float(r['wind_speed_ms']),float(r['wind_dir_met_deg'])] for r in old])
    lab5000,w5000,dist5000=assign(legacy_draws,reps)
    _,w800,_=assign(legacy_draws[pool_idx],reps)
    wold=np.array([float(r['probability_weight']) for r in old])
    assert np.max(np.abs(wold-w800))<1e-10,'Legacy 800-pool reconstruction failed'
    write('legacy_representatives_reweighted_5000.csv',[
        scenario_row(old[i]['scenario_id'],*reps[i],w5000[i],old_weight_800=float(wold[i]),
                     assigned_count_5000=int(np.sum(lab5000==i)),weight_delta=float(w5000[i]-wold[i])) for i in range(len(reps))])
    write('legacy_draw_assignment_5000.csv',[
        dict(draw_id=i,record_id=train[idx]['record_id'],scenario_id=old[lab5000[i]]['scenario_id'],
             in_selection_pool=int(i in set(pool_idx.tolist()))) for i,idx in enumerate(legacy_idx)])
    conditional_idx=np.random.default_rng(42).integers(0,len(conditional),size=5000)
    draws=np.array([[conditional[i]['wind_speed_ms'],conditional[i]['wind_dir_met_deg']] for i in conditional_idx])
    kept=select(draws[pool_idx],150);newreps=draws[pool_idx[kept]]
    labels,weights,dist=assign(draws,newreps)
    assert np.all(weights>0) and abs(weights.sum()-1)<1e-12
    assert np.all(newreps[:,0]<=maxwind)
    write('conditional_scenarios_150.csv',[
        scenario_row(f'W{i:03d}',*newreps[i],weights[i],assigned_count_5000=int(np.sum(labels==i)),
                     representative_draw_id=int(pool_idx[kept[i]]),
                     representative_record_id=conditional[conditional_idx[pool_idx[kept[i]]]]['record_id']) for i in range(150)])
    poolset=set(pool_idx.tolist())
    write('conditional_draw_assignment_5000.csv',[
        dict(draw_id=i,record_id=conditional[idx]['record_id'],wind_speed_ms=float(draws[i,0]),
             wind_dir_met_deg=float(draws[i,1]),scenario_id=f'W{labels[i]:03d}',
             in_selection_pool=int(i in poolset)) for i,idx in enumerate(conditional_idx)])
    kept_hold=[r for r in hold if r['in_operating_domain']]
    write('holdout_conditional_unreduced.csv',[
        scenario_row(f'H{i:03d}',r['wind_speed_ms'],r['wind_dir_met_deg'],1/len(kept_hold),record_id=r['record_id'],storm_id=r['storm_id'])
        for i,r in enumerate(kept_hold)])
    # Mapping and all counts are separately checked, not merely normalized.
    for r in mapped:assert abs(math.hypot(r['east_ms'],r['north_ms'])-r['wind_speed_ms'])<1e-10
    manifest=dict(version='paired-wind-v2-20260907',source_sha256=hashes,
                  generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  preset_sha256=hashlib.sha256((ROOT/'formal_config.json').read_bytes()).hexdigest(),
                  python=platform.python_version(),numpy=np.__version__,
                  source_counts=dict(events=len(events),storm_ids=len(set(r['storm_id'] for r in events)),
                                     observations=len(obs),train=len(train),holdout=len(hold)),
                  operating_domain=dict(definition=f'0 <= ERA5 10m mean wind speed <= {maxwind} m/s',
                      status='synthetic operational envelope, not hardware certification or flight permission',
                      train_retained=len(conditional),train_excluded=len(train)-len(conditional),
                      train_probability=len(conditional)/len(train),holdout_retained=len(kept_hold),
                      holdout_excluded=len(hold)-len(kept_hold),holdout_probability=len(kept_hold)/len(hold)),
                  law='Equal event probability then uniform 25-hourly-observation choice; equivalent to uniform rows before global conditioning. Not per-event renormalization after filtering.',
                  sampling=dict(seed=42,bit_generator='PCG64',paired=True,candidates=5000,selection_pool=800,
                                representatives=150,probability_denominator=5000,
                                selection_pool_indices=pool_idx.tolist(),representative_pool_indices=kept.tolist(),
                                selection_speed_std=scale_of(draws[pool_idx]),assignment_speed_std=scale_of(draws),
                                distance='sqrt(((speed difference)/population speed std)^2 + (circular angle difference/180)^2)',
                                tie_rule='first argmin in input order',weights_sum=float(weights.sum()),
                                mean_assignment_distance=dist),
                  legacy_repair=dict(max_800_reconstruction_error=float(np.max(np.abs(wold-w800))),
                                     l1_weight_change=float(np.sum(abs(w5000-wold))),
                                     max_weight_change=float(np.max(abs(w5000-wold))),
                                     weights_sum=float(w5000.sum()),mean_assignment_distance=dist5000),
                  limitations=['65 catalog events are 64 storm IDs; train/holdout are separated by storm ID.',
                      'These are historical-window 10m reanalysis snapshots, not flight-altitude gust measurements.',
                      'Reference time is 50km approach/closest approach proxy, NOT actual landfall or signal cancellation.',
                      'No new claim of verified post-cancellation residual wind; timezone/catalog alignment still needs external audit.',
                      'Only two held-out storms: weak tail generalization evidence. Final publication needs storm-group validation.',
                      'Conditional model guarantees target coverage only inside declared operating domain when route feasible.',
                      'Excluded probability mass is reported, not hidden. Outside-domain recovery is not scheduled in this stationary model.',
                      'Scenario reduction tail-loss fidelity must be tested with full 5000 and held-out recourse before publication.'])
    manifest['output_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.glob('*.csv'))}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:manifest[k] for k in ['source_counts','operating_domain','legacy_repair']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
