"""Freeze external storm IDs from IBTrACS, then request ERA5 and validate grid and hours."""
import csv, json, math, hashlib, argparse, logging
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone, timedelta
BASE=Path(__file__).resolve().parent/'extension'/'data'
DATASET='reanalysis-era5-single-levels'
URL='https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.WP.list.v04r01.csv'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def stamp(t):return datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
def distance(r):
    f,g,x,y=map(math.radians,[22.1987,113.5439,float(r['LAT']),float(r['LON'])])
    return 12742*math.asin(math.sqrt(math.sin((x-f)/2)**2+math.cos(x)*math.cos(f)*math.sin((y-g)/2)**2))
def freeze(source):
    d=defaultdict(list)
    with source.open(encoding='utf-8-sig') as file:
        for r in csv.DictReader(file):
            if r['SEASON']=='2026' and r['BASIN']=='WP':
                d[r['SID']].append({k:r[k] for k in ('SID','NAME','ISO_TIME','LAT','LON','TRACK_TYPE','USA_WIND','WMO_WIND')})
    records=[]
    if not d:raise ValueError('no tracks')
    with (BASE/'tracks.csv').open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(next(iter(d.values()))[0]),lineterminator='\n');out.writeheader()
        for sid,rows in sorted(d.items()):
            out.writerows(rows)
            r=min(rows,key=lambda r:(distance(r),r['ISO_TIME']))
            t=stamp(r['ISO_TIME'])
            if distance(r)>800 or not 6<=t.month<=11:continue
            dates=sorted({(t+timedelta(hours=i)).date() for i in range(6,31)})
            request=dict(product_type=['reanalysis'],variable=['10m_u_component_of_wind','10m_v_component_of_wind'],
               year=['2026'],month=sorted({x.strftime('%m') for x in dates}),day=sorted({x.strftime('%d') for x in dates}),
               time=[f'{h:02}:00' for h in range(24)],area=[22.41,113.315,21.91,113.815],
               data_format='netcdf',download_format='unarchived')
            records.append(dict(closest=r,km=distance(r),request=request))
    save(BASE/'freeze.json',dict(url=URL,source_sha256=sha(source),date='2026-12-15',last=max(r['ISO_TIME'] for rows in d.values() for r in rows),
        extract_sha256=sha(BASE/'tracks.csv'),dataset=DATASET,events=records,cutoff='2025-10-18T00:00:00+08:00',
        policy='Fixed 25 prior layouts and both archived deployments. Chronological 2026 WP, nearest track June-Nov <=800 km, +6..30 h UTC, conditional <=10 m/s. No parameter selection.'))
def events():
    f=json.loads((BASE/'freeze.json').read_bytes())
    if sha(BASE/'tracks.csv')!=f['extract_sha256']:raise ValueError('track mismatch')
    return f['events']
def fetch(only=None):
    import cdsapi
    logging.disable(logging.CRITICAL)
    client=cdsapi.Client(quiet=True,progress=False,timeout=25,retry_max=2,sleep_max=12)
    for e in events():
        sid=e['closest']['SID']
        if only and sid not in only:continue
        dest=BASE/(sid+'.nc')
        if dest.exists():continue
        import fcntl
        lock_dir=BASE.parents[1]/'runs'/'p2'
        lock_dir.mkdir(parents=True,exist_ok=True)
        lock=(lock_dir/(sid+'.lock')).open('w')
        fcntl.flock(lock,fcntl.LOCK_EX)
        if dest.exists():continue
        tmp=dest.with_suffix('.work')
        try:
            print('Requesting',sid,flush=True)
            client.retrieve(DATASET,e['request'],str(tmp))
            if tmp.read_bytes()[:3] not in (b'CDF',b'\x89HD'):raise ValueError('NetCDF signature')
            tmp.replace(dest)
            print('Retrieved',sid,dest.stat().st_size,flush=True)
        except Exception as exc:
            print('Failed',sid,type(exc).__name__,getattr(getattr(exc,'response',None),'status_code',None),flush=True)
def extract(file,start):
    import netCDF4 as nc
    with nc.Dataset(file) as ds:
        yi,xi=[int(abs(ds[k][:]-a).argmin()) for k,a in [('latitude',22.16),('longitude',113.565)]]
        if (float(ds['latitude'][yi]),float(ds['longitude'][xi]))!=(22.25,113.5):raise ValueError('grid')
        tv=ds['valid_time']
        dates=nc.num2date(tv[:],tv.units,only_use_cftime_datetimes=False)
        lookup={t.strftime('%Y-%m-%dT%H:%M:%S'):j for j,t in enumerate(dates)}
        if len(lookup)!=len(dates):raise ValueError('duplicate hours')
        hours=[]
        for h in range(25):
            t=start+timedelta(hours=h)
            j=lookup[t.strftime('%Y-%m-%dT%H:%M:%S')]
            u,v=[float(ds[k][j,yi,xi]) for k in ('u10','v10')]
            if not math.isfinite(u+v):raise ValueError('invalid wind')
            hours.append(dict(utc=t.isoformat(),u=u,v=v))
    return dict(file=file.name,sha256=sha(file),grid=[22.25,113.5],hours=hours)
def build():
    data=[]
    for e in events():
        r=e['closest']
        p=BASE/(r['SID']+'.nc')
        if not p.is_file():continue
        data.append(dict(sid=r['SID'],name=r['NAME'],**extract(p,stamp(r['ISO_TIME'])+timedelta(hours=6))))
    if not data:raise ValueError('no local CDS files')
    save(BASE/'external.json',data)

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--tracks',type=Path);a.add_argument('--fetch',action='store_true')
    a.add_argument('--only',nargs='+')
    args=a.parse_args()
    if args.tracks:freeze(args.tracks)
    elif args.fetch:fetch(args.only)
    else:build()
