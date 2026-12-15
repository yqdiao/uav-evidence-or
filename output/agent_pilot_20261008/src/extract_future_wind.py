"""Extract a fixed 6-hour development evaluation window from existing ERA5 cache."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import csv
import hashlib
import json
import math
import xarray as xr
from pilot_runtime import BASE, write_json

raw=Path('typhoon_wind_pipeline/data/raw/era5')
events=json.loads((BASE/'data/development_events.json').read_text())['events']
summaries=[]
for event in events:
    t0=datetime.fromisoformat(event['T0_proposed']);end=t0+timedelta(hours=6)
    files=list(raw.glob('era5_'+event['storm_id']+'_*.nc'))
    if len(files)!=1:raise ValueError('Expected one unambiguous cached file')
    source=files[0];selected=[]
    with xr.open_dataset(source) as ds:
        point=ds.sel(latitude=22.16,longitude=113.565,method='nearest')
        time_name='valid_time' if 'valid_time' in point.coords else 'time'
        units={name:point[name].attrs.get('units') for name in ['u10','v10']}
        if any(v not in ['m s**-1','m s-1','m/s'] for v in units.values()):raise ValueError('Unverified source wind unit')
        for time_index,stamp in enumerate(point[time_name].values):
            timestamp=datetime.fromtimestamp(int(stamp.astype('datetime64[s]').astype('int64')),tz=timezone.utc)
            if not t0<timestamp<=end:continue
            u=float(point['u10'].isel({time_name:time_index}).values.squeeze())
            v=float(point['v10'].isel({time_name:time_index}).values.squeeze())
            selected.append({'timestamp_utc':timestamp.isoformat(),'storm_id':event['storm_id'],
                'wind_speed_ms':math.hypot(u,v),'wind_dir_met_deg':math.degrees(math.atan2(-u,-v))%360,
                'east_ms':u,'north_ms':v,'in_operating_domain':math.hypot(u,v)<=10})
        coords={'latitude':float(point.latitude),'longitude':float(point.longitude)}
    retained=[r for r in selected if r['in_operating_domain']]
    if not retained:raise ValueError('No evaluation observations in operating domain')
    for i,r in enumerate(selected):r['probability_weight']=1/len(retained) if r['in_operating_domain'] else 0;r['scenario_id']=f'E{i:03d}'
    path=BASE/'data/runtime'/(event['event_id']+'_evaluation_6h.csv')
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(selected[0]));w.writeheader();w.writerows(selected)
    manifest_path=BASE/'data/runtime'/(event['event_id']+'_wind_manifest.json')
    manifest=json.loads(manifest_path.read_text())
    manifest.update({'mission_evaluation_ready':True,'mission_evaluation_note':'Development assumption: hourly samples in (T0,T0+6h], conditioned on <=10 m/s; not a verified actual flight or as-issued forecast.',
        'evaluation_horizon_hours':6,'evaluation_rows':len(selected),'evaluation_in_domain_rows':len(retained),
        'evaluation_excluded_probability_mass':1-len(retained)/len(selected),'evaluation_file':str(path.relative_to(BASE)),
        'evaluation_file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'evaluation_raw_netcdf':str(source),
        'evaluation_raw_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'evaluation_grid':coords,
        'evaluation_units':units,'evaluation_start_utc':selected[0]['timestamp_utc'],'evaluation_end_utc':selected[-1]['timestamp_utc']})
    write_json(manifest_path,manifest)
    summaries.append({k:manifest[k] for k in ['event_id','evaluation_rows','evaluation_in_domain_rows','evaluation_start_utc','evaluation_end_utc','evaluation_grid']})
write_json(BASE/'results/future_wind_extraction.json',summaries)
print(json.dumps(summaries,ensure_ascii=False,indent=2))
