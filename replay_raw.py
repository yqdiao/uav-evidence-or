"""Reconstruct provenance indexes and compare raw archives with the frozen inputs."""
from pathlib import Path
from datetime import datetime, timezone
import csv, json, hashlib, math, gzip
from bs4 import BeautifulSoup
from netCDF4 import Dataset, num2date
import sys, io

root=Path(__file__).resolve().parent
raw=root/'typhoon_wind_pipeline/data/raw'
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))
def require(cond, msg):
    if not cond:
        raise ValueError(msg)
def index(name,rows):
    file=root/'catalog'/name
    out=io.StringIO()
    w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    if '--build' in sys.argv:
        file.write_bytes(out.getvalue().encode('utf-8-sig'))
    else:
        require(file.read_text(encoding='utf-8-sig')==out.getvalue(),name)
def rel(f):
    return f.relative_to(root).as_posix()

reports=[]
for m in sorted(root.glob('output/*/data/source_manifest.json')):
    for r in json.loads(m.read_text()):
        sid=r.get('id') or r['source_id']
        recovered=sid=='SAOLA_FORECAST'
        if recovered:
            html=root/'catalog/recovered/SAOLA_FORECAST.html'
            info=json.loads(html.with_suffix('.json').read_text())
            require(info['url']==r['url'] and r['archive_status']=='failed',sid)
            article=text=html.with_suffix('.txt')
            stamp=info['retrieved_utc']
            selector='.baseContent.NEWS'
        else:
            html=m.parent.parent/r['raw_file']
            text=m.parent.parent/r['text_file']
            require(digest(html)==(r.get('raw_sha256') or r['html_sha256']),html)
            require(digest(text)==r['text_sha256'],text)
            article=text.with_suffix('.article.txt') if 'source_id' in r else text
            selector='div.newscontent' if sid=='SAOLA_SPORTS' else 'section.news-details article'
            stamp=r['retrieved_at_utc']
        soup=BeautifulSoup(html.read_bytes().decode('utf-8'),'html.parser')
        node=soup.select_one(selector)
        require(node is not None,html)
        if 'source_id' in r and not recovered:
            body='\n'.join(s.strip() for s in node.get_text('\n').splitlines() if s.strip())
        else:
            body=node.get_text('\n',strip=True).replace('\n查看圖庫','').strip()
        require(body==article.read_text().strip() and len(body)>0,sid)
        reports.append(dict(id=sid,url=r['url'],retrieved_utc=stamp,stage='later_recovery' if recovered else 'original_archive',
          html=rel(html),article=rel(article),selector=selector,html_sha256=digest(html),article_sha256=digest(article),original_manifest=rel(m)))
require(len(set(r['id'] for r in reports))==16,'report count')
index('report_files.csv',reports)
print('Re-extracted',len(reports),'articles')

expected,name=(raw/'ibtracs.sha256').read_text().split()
with gzip.open(raw/(name+'.gz'),'rb') as stream:
    h=hashlib.sha256()
    while chunk:=stream.read(1048576):
        h.update(chunk)
    require(h.hexdigest()==expected,'IBTrACS unpacked checksum')
with gzip.open(raw/(name+'.gz'),'rt') as stream:
    require(stream.readline().startswith('SID,SEASON,'),'IBTrACS header')
    ids={s.split(',',1)[0].strip() for s in stream}
require(all(r['storm_id'] in ids for r in read(raw.parent/'typhoon_events.csv')),'unmatched IBTrACS SID')
print('IBTrACS checksum and event IDs OK')

inventory=[]
values={}
links=[]
for f in sorted(root.glob('**/raw/era5/*.nc')):
    with Dataset(f) as ds:
        tn=ds['valid_time'] if 'valid_time' in ds.variables else ds['time']
        dates=num2date(tn[:],tn.units,only_use_cftime_datetimes=False)
        y,x=[min(range(len(ds[k])),key=lambda i:abs(float(ds[k][i])-v)) for k,v in [('latitude',22.16),('longitude',113.565)]]
        u,v=[ds[k][:,y,x] for k in ('u10','v10')]
        sid=f.stem.split('_')[1]
        for t,a,b in zip(dates,u,v):
            values.setdefault((sid,t.replace(tzinfo=timezone.utc)),[]).append((f,float(a),float(b)))
        inventory.append(dict(file=rel(f),storm_id=sid,start_utc=min(dates).isoformat(),end_utc=max(dates).isoformat(),
          hours=len(dates),lat=float(ds['latitude'][y]),lon=float(ds['longitude'][x]),sha256=digest(f)))
for f in [root/'catalog/hourly_wind.csv',*sorted(root.glob('output/*/data/runtime/*_evaluation_6h.csv'))]:
    rows=read(f)
    for r in rows:
        t=datetime.fromisoformat(r.get('timestamp') or r['timestamp_utc'])
        candidates=values.get((r['storm_id'],t),[])
        matches=[a for a,u,v in candidates if math.hypot(u-float(r['east_ms']),v-float(r['north_ms']))<1e-5]
        require(matches,(f.name,t,candidates[:1]))
        links.append(dict(table=rel(f),storm_id=r['storm_id'],utc=t.isoformat(),matching_files='|'.join(sorted(map(rel,matches)))))
    print(f.name,len(rows))
require(len(inventory)==88 and len(links)==1655,'unexpected coverage')
index('netcdf_files.csv',inventory)
index('wind_lineage.csv',links)
print('Raw data replay passed')
