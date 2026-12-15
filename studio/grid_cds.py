"""Retrieve and verify the four native grid cells used by the original area request."""
import sys,logging,zipfile,hashlib,json
from datetime import timedelta
from pathlib import Path
from frontier_cds import DATASET,REQUEST,OUT,nw
CELLS=[('era5',22.25,113.50),('ne',22.25,113.75),('sw',22.0,113.50),('se',22.0,113.75)]
def request(lat,lon):return dict(REQUEST,location=dict(latitude=lat,longitude=lon))
def download(folder):
    import cdsapi
    logging.disable(logging.CRITICAL)
    c=cdsapi.Client(quiet=True,progress=False,timeout=25,retry_max=2,sleep_max=10)
    for k,y,x in CELLS:
        dest=folder/(k+'.zip')
        if dest.exists():continue
        tmp=dest.with_suffix('.partial')
        print(k,flush=True)
        try:
            c.retrieve(DATASET,request(y,x),str(tmp))
            with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
            tmp.replace(dest)
        except Exception as e:
            print(type(e).__name__,getattr(getattr(e,'response',None),'status_code',None),flush=True)
            raise SystemExit(1)
def verify(folder):
    import netCDF4 as nc,numpy as np
    old=next(nw.BASE.glob('2026183N17115.nc'))
    rows=[];archive={}
    with nc.Dataset(old) as ds:
        assert list(ds['latitude'][:])==[22.25,22.0] and list(ds['longitude'][:])==[113.5,113.75]
        for k,y,x in CELLS:
            path=folder/(k+'.zip')
            with zipfile.ZipFile(path) as z:
                name,=z.namelist()
                assert name.endswith('.nc') and z.getinfo(name).file_size<5000000
                raw=z.read(name)
            p=folder/(k+'.nc')
            if not p.exists():p.write_bytes(raw)
            assert raw==p.read_bytes()
            with nc.Dataset(k,memory=raw) as f:
                assert float(f['latitude'][:])==y and float(f['longitude'][:])==x
                times=f['valid_time']
                assert times.units==ds['valid_time'].units
                ts=nc.num2date(times[:],times.units,only_use_cftime_datetimes=False)
                assert len(ts)==1512 and all(b-a==timedelta(hours=1) for a,b in zip(ts,ts[1:]))
                assert all(f[u].units=='m s**-1' and not f[u][:].mask.any() and np.isfinite(f[u][:]).all() for u in ('u10','v10'))
                archive[k]={t.strftime('%Y-%m-%dT%H:%MZ'):(float(u),float(v)) for t,u,v in zip(ts,f['u10'][:],f['v10'][:])}
                yi,xi=list(ds['latitude'][:]).index(y),list(ds['longitude'][:]).index(x)
                assert np.array_equal(times[:48],ds['valid_time'][:])
                err=max(float(np.max(np.abs(f[u][:48]-ds[u][:,yi,xi]))) for u in ('u10','v10'))
                assert err<1.e-6
                rows.append(dict(file=p.name,member=name,request=request(y,x),zip=nw.sha(path),nc=nw.sha(p),max_component_error=err))
    events=[]
    for e in nw.events():
        times=[f"2026-{e['request']['month'][0]}-{day}T{hour}Z" for day in e['request']['day'] for hour in e['request']['time']]
        assert len(times)==48 and all(t in a for t in times for a in archive.values())
        events.append(dict(sid=e['closest']['SID'],start=times[0],end=times[-1],hours=len(times),grid_cells=4))
    return dict(dataset=DATASET,grid=rows,events=events,reference=nw.sha(old),reference_hours=48)
if __name__=='__main__':
    folder=Path(sys.argv[2]) if len(sys.argv)>2 else OUT
    if sys.argv[1:2]==['--fetch']:download(folder)
    data=verify(folder)
    if not (folder/'grid.json').exists():nw.save(folder/'grid.json',data)
    print(data['events'])
