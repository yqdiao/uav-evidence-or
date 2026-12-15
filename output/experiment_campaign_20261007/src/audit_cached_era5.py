"""Independent reconstruction of observation CSV from existing NetCDF cache.
No network retrieval, no fitting, and no later data added to the campaign.
"""
import hashlib,json,math
from pathlib import Path
import numpy as np
import pandas as pd
import xarray as xr
from campaign_solver import save_json
R=Path(__file__).resolve().parents[1]
CACHE=Path('typhoon_wind_pipeline/data/raw/era5')
events=pd.read_csv(R/'data/raw/typhoon_events.csv')
observed=pd.read_csv(R/'data/raw/wind_observations.csv')
observed['timestamp']=pd.to_datetime(observed['timestamp'],utc=True)
rebuilt=[];manifest=[]
for _,e in events.iterrows():
    ref=e['landfall_time'] if pd.notna(e['landfall_time']) else e['closest_approach_time']
    start=pd.Timestamp(ref)+pd.Timedelta(hours=6);end=pd.Timestamp(ref)+pd.Timedelta(hours=30)
    if start.tzinfo is None:start=start.tz_localize('UTC');end=end.tz_localize('UTC')
    f=CACHE/f"era5_{e['storm_id']}_{start.strftime('%Y%m%d%H')}_{end.strftime('%Y%m%d%H')}.nc"
    assert f.exists(),f
    with xr.open_dataset(f) as ds:
        pt=ds.sel(latitude=22.16,longitude=113.565,method='nearest')
        tn='valid_time' if 'valid_time' in pt.coords else 'time'
        ts=pd.to_datetime(pt[tn].values,utc=True)
        u=np.asarray(pt['u10'].values,dtype=float).reshape(-1)
        v=np.asarray(pt['v10'].values,dtype=float).reshape(-1)
        assert len(ts)==len(u)==len(v),'no silent truncation'
        manifest.append(dict(file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
            latitude=float(pt.latitude),longitude=float(pt.longitude),u_unit=pt['u10'].attrs.get('units'),
            v_unit=pt['v10'].attrs.get('units'),time_min=str(ts.min()),time_max=str(ts.max())))
        for t,x,y in zip(ts,u,v):
            if start<=t<=end:
                rebuilt.append(dict(storm_id=e['storm_id'],timestamp=t,
                    wind_speed_ms=math.hypot(x,y),wind_dir_deg=(math.degrees(math.atan2(-x,-y))+360)%360))
df=pd.DataFrame(rebuilt)
cols=['storm_id','timestamp','wind_speed_ms','wind_dir_deg']
a=observed[cols].sort_values(cols).reset_index(drop=True);b=df[cols].sort_values(cols).reset_index(drop=True)
assert len(a)==len(b)==1625
assert a[['storm_id','timestamp']].equals(b[['storm_id','timestamp']])
sp=float(np.max(abs(a.wind_speed_ms-b.wind_speed_ms)))
di=float(np.max(abs((a.wind_dir_deg-b.wind_dir_deg+180)%360-180)))
assert sp<1e-10 and di<1e-10,(sp,di)
save_json(R/'results/E6_raw_netcdf_audit.json',dict(status='PASS',records=len(a),periods=len(events),
    unique_storms=len(set(events.storm_id)),speed_max_abs_error=sp,direction_max_circular_error=di,
    source_scope='existing cached NetCDF independently reconstructed; no claim of a new CDS download or as-issued availability',
    files=manifest))
print('PASS',len(a),sp,di,flush=True)
