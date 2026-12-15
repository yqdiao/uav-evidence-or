"""Check a single official CDS response covering all the held-out windows."""
import hashlib,zipfile,sys,json
from pathlib import Path
import new_wind as nw,external_eval as ex
from datetime import timedelta
from math import hypot
OUT=Path(__file__).resolve().parent/'frontier'
DATASET='reanalysis-era5-single-levels-timeseries'
REQUEST={'variable':['10m_u_component_of_wind','10m_v_component_of_wind'],'location':{'longitude':113.5,'latitude':22.25},'date':['2026-07-02/2026-09-02'],'data_format':'netcdf'}
def get(path):
    import cdsapi
    if path.exists():raise FileExistsError('choose a new file')
    cdsapi.Client(quiet=True,progress=False).retrieve(DATASET,REQUEST,str(path))
def check(folder=OUT):
    import netCDF4 as nc
    path=folder/'era5.zip'
    with zipfile.ZipFile(path) as z:
        name,=z.namelist()
        assert name.endswith('.nc') and z.getinfo(name).file_size<5000000
        raw=z.read(name)
    ncfile=folder/'era5.nc'
    if not ncfile.exists():ncfile.write_bytes(raw)
    assert raw==ncfile.read_bytes()
    with nc.Dataset('era5',memory=raw) as ds:
        assert (float(ds['latitude'][:]),float(ds['longitude'][:]))==(22.25,113.5)
        t=ds['valid_time']
        st=nc.num2date(t[:],t.units,only_use_cftime_datetimes=False)
        assert all(x.units=='m s**-1' and not x[:].mask.any() for x in (ds['u10'],ds['v10']))
        xy={dt.strftime('%Y-%m-%dT%H:%MZ'):(float(u),float(v)) for dt,u,v in zip(st,ds['u10'][:],ds['v10'][:])}
        assert len(xy)==1512 and all(b-a==timedelta(hours=1) for a,b in zip(st,st[1:]))
    winds=ex.winds()['winds'];per=[];obs=[]
    for e in nw.events():
        sid=e['closest']['SID']
        sub=[w for w in winds if w['sid']==sid]
        assert len(sub)==25
        err=[]
        for w in sub:
            u,v=xy[w['utc']]
            err.append(hypot(u-w['u'],v-w['v']))
            obs.append(dict(sid=sid,utc=w['utc'],u=u,v=v,p=1/125))
        per.append(dict(sid=sid,name=e['closest']['NAME'],hours=len(err),mean=sum(err)/len(err),maximum=max(err),flips=sum(hypot(*xy[w['utc']])>10 for w in sub)))
    assert len(obs)==125 and max(r['flips'] for r in per)==0
    old=json.loads((ex.OUT/'cds_check.json').read_bytes())[0]
    cross=max(hypot(xy[h['utc'][:16]+'Z'][0]-h['u'],xy[h['utc'][:16]+'Z'][1]-h['v']) for h in old['hours'])
    return dict(dataset=DATASET,doi='10.24381/1cf1ad76',request=REQUEST,member=name,archive=nw.sha(path),raw=nw.sha(ncfile),reference=ex.winds()['sha256'],hours=len(xy),storms=per,cross_max=cross,winds=obs)
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fetch':get(Path(sys.argv[2]))
    else:
        data=check()
        nw.save(OUT/'cds.json',data)
        print(data['storms'],data['cross_max'])
