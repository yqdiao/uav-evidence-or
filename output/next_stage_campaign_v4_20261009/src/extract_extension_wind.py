"""Inspect actual cached coverage; never invent a missing evaluation window."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import csv, hashlib, json, math
import xarray as xr
from pilot_runtime import BASE, write_json

def main():
    raw=Path('typhoon_wind_pipeline/data/raw/era5')
    events=json.loads((BASE/'data/development_events.json').read_text())['events'];summaries=[]
    for e in events:
        t0=datetime.fromisoformat(e['T0_proposed']);end=t0+timedelta(hours=6)
        files=list(raw.glob('era5_'+e['storm_id']+'_*.nc'))+list((BASE/'data/raw/era5').glob('era5_'+e['storm_id']+'_*.nc'));chosen={};units={};grid={};coverage=[]
        for source in sorted(files):
            with xr.open_dataset(source) as ds:
                point=ds.sel(latitude=22.16,longitude=113.565,method='nearest')
                tn='valid_time' if 'valid_time' in point.coords else 'time'
                units={k:point[k].attrs.get('units') for k in ['u10','v10']}
                if any(v not in ['m s**-1','m s-1','m/s'] for v in units.values()):raise ValueError('Unverified wind units')
                grid={'latitude':float(point.latitude),'longitude':float(point.longitude)}
                stamps=[datetime.fromtimestamp(int(t.astype('datetime64[s]').astype('int64')),tz=timezone.utc) for t in point[tn].values]
                coverage.append({'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                    'first':min(stamps).isoformat(),'last':max(stamps).isoformat()})
                for i,t in enumerate(stamps):
                    if not t0<t<=end:continue
                    u=float(point.u10.isel({tn:i}).values.squeeze());v=float(point.v10.isel({tn:i}).values.squeeze())
                    row={'timestamp_utc':t.isoformat(),'storm_id':e['storm_id'],'wind_speed_ms':math.hypot(u,v),
                         'wind_dir_met_deg':math.degrees(math.atan2(-u,-v))%360,'east_ms':u,'north_ms':v,
                         'in_operating_domain':math.hypot(u,v)<=10}
                    if t.isoformat() in chosen and chosen[t.isoformat()]!=row:raise ValueError('Conflicting cache observations')
                    chosen[t.isoformat()]=row
        selected=[chosen[k] for k in sorted(chosen)];retained=[r for r in selected if r['in_operating_domain']]
        ready=len(selected)==6 and bool(retained)
        p=BASE/'data/runtime'/(e['event_id']+'_wind_manifest.json');m=json.loads(p.read_text())
        m.update(mission_evaluation_ready=ready,evaluation_horizon_hours=6,evaluation_rows=len(selected),
             evaluation_in_domain_rows=len(retained),evaluation_grid=grid,evaluation_units=units,evaluation_cache_coverage=coverage,
             evaluation_excluded_probability_mass=1-len(retained)/len(selected) if selected else None,
             mission_evaluation_note='Six hourly static future-wind scenarios for retrospective development; not an actual flight trajectory or an as-issued forecast.' if ready else 'Cached NetCDF does not fully cover (T0,T0+6h]; evaluation is unavailable, not replaced by later samples.')
        if selected:
            for i,r in enumerate(selected):r.update(probability_weight=1/len(retained) if r['in_operating_domain'] else 0,scenario_id=f'E{i:03d}')
            path=BASE/'data/runtime'/(e['event_id']+'_evaluation_6h.csv')
            with path.open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(selected[0]));w.writeheader();w.writerows(selected)
            m.update(evaluation_file=str(path.relative_to(BASE)),evaluation_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                evaluation_start_utc=selected[0]['timestamp_utc'],evaluation_end_utc=selected[-1]['timestamp_utc'])
        write_json(p,m);summaries.append({k:m[k] for k in ['event_id','training_storm_count','training_rows','conditional_training_rows','mission_evaluation_ready','evaluation_rows','evaluation_in_domain_rows']})
    write_json(BASE/'results/future_wind_extraction.json',summaries);print(json.dumps(summaries,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
