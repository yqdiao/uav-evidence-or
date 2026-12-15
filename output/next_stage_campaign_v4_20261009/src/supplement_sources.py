"""Bounded supplementary retrieval, with unchanged event cutoffs and raw evidence."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,hashlib,time,shutil
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup

BASE=Path(__file__).resolve().parents[1]
PROJECT=BASE.parents[1]
SOURCES=[
 ('RAGASA_2025_MUSEUM','https://www.gov.mo/zh-hant/news/1176563/','水浸'),
 ('RAGASA_2025_SPORT_PRE_CUTOFF','https://www.gov.mo/zh-hant/news/1176589/','樺加沙'),
 ('RAGASA_2025_SCHOOLS','https://www.gov.mo/zh-hant/news/1176591/','學校'),
 ('RAGASA_2025_IAM_RECOVERY','https://www.gov.mo/zh-hant/news/1176649/','市政署')]

def save(path,obj):
 p=BASE/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def fetch(item):
 sid,url,expected=item;start=time.perf_counter()
 rawp=BASE/'data/raw'/f'{sid}.html'
 r=requests.get(url,timeout=(10,30),headers={'User-Agent':'MacauTyphoonAcademicPrototype/1.0'})
 r.raise_for_status();rawp.write_bytes(r.content)
 soup=BeautifulSoup(r.content,'html.parser');section=soup.select_one('section.news-details')
 if not section:raise ValueError('Scoped article missing')
 article=section.select_one('article');stamp=section.select_one('time[datetime]');heading=section.select_one('h1')
 if not article or not stamp:raise ValueError('Scoped publication time missing')
 text=article.get_text('\n',strip=True).replace('\n查看圖庫','').strip()
 if expected not in text:raise ValueError('Content identity mismatch')
 pub=datetime.fromisoformat(stamp['datetime']);pub=pub.replace(tzinfo=timezone(timedelta(hours=8))) if pub.tzinfo is None else pub
 t0=datetime.fromisoformat('2025-09-25T00:45:00+08:00');admitted=t0-timedelta(hours=96)<=pub<=t0
 tp=BASE/'data/text'/f'{sid}.txt';tp.write_text(text+'\n')
 info=dict(id=sid,event_id='EXT_RAGASA_2025',url=url,final_url=r.url,status='ARCHIVED',title=heading.get_text(' ',strip=True),
  publication_time=pub.isoformat(),T0=t0.isoformat(),time_admitted=admitted,time_rejection_reason=None if admitted else 'AFTER_T0_OR_OUTSIDE_WINDOW',
  raw_file=str(rawp.relative_to(BASE)),raw_sha256=sha(rawp),text_file=str(tp.relative_to(BASE)),text_sha256=sha(tp),
  historical_version_verified=False,retrieved_at_utc=datetime.now(timezone.utc).isoformat(),retrieval_seconds=time.perf_counter()-start)
 doc=dict(source_id=sid,event_id=info['event_id'],title=info['title'],text=text,published_lower=pub.isoformat(),published_upper=pub.isoformat(),
  body_update_time=None,T0_proposed=t0.isoformat(),historical_version_verified=False,url=url,text_sha256=sha(tp))
 return info,doc

def main():
 start=time.perf_counter();manifest=json.loads((BASE/'data/source_manifest.json').read_text());docs=[json.loads(x) for x in (BASE/'data/development_corpus.jsonl').read_text().splitlines()]
 known={d['source_id'] for d in docs}
 with ThreadPoolExecutor(max_workers=2) as pool:
  for info,doc in pool.map(fetch,SOURCES):
   manifest=[x for x in manifest if x['id']!=info['id']]+[info]
   if info['time_admitted'] and doc['source_id'] not in known:docs.append(doc);known.add(doc['source_id'])
 save('data/source_manifest.json',manifest)
 (BASE/'data/development_corpus.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in docs))
 url='https://www.openstreetmap.org/api/0.6/way/206824050/full.json'
 r=requests.get(url,timeout=(10,30),headers={'User-Agent':'MacauTyphoonAcademicPrototype/1.0'});r.raise_for_status()
 rawp=BASE/'data/raw/MUSEUM_OSM.json';rawp.write_bytes(r.content);data=r.json()
 w=next(x for x in data['elements'] if x['type']=='way' and x['id']==206824050)
 assert '海事博物館' in w['tags'].get('name:zh',w['tags'].get('name',''))
 nodes={x['id']:x for x in data['elements'] if x['type']=='node'};coords=[nodes[i] for i in w['nodes']]
 box={'south':min(x['lat'] for x in coords),'north':max(x['lat'] for x in coords),'west':min(x['lon'] for x in coords),'east':max(x['lon'] for x in coords)}
 reg=json.loads((PROJECT/'output/development_integration_20261009/data/geography_registry.json').read_text())
 for g in reg:
  src=PROJECT/'output/development_integration_20261009'/g['source_file'];dest=BASE/g['source_file'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy(src,dest)
 reg.append(dict(feature_id='MARITIME_MUSEUM',name='海事博物館',aliases=['海事博物館','澳門海事博物館'],latitude=(box['south']+box['north'])/2,
  longitude=(box['west']+box['east'])/2,crs='WGS84',geometry_type='representative_point_of_current_OSM_facility_boundary',representative_rule='bounding_box_midpoint',
  bbox=box,geometry_status='sourced_current_proxy',source_file=str(rawp.relative_to(BASE)),source_sha256=sha(rawp),source_url=url,
  osm_way_id=w['id'],osm_way_version=w['version'],osm_way_timestamp=w['timestamp'],attribution='© OpenStreetMap contributors, ODbL 1.0',
  official_identity_evidence='RAGASA_2025_MUSEUM',historical_geometry_verified=False,flight_target_point_verified=False,launch_eligibility='unknown'))
 save('data/geography_registry.json',reg)
 places=json.loads((BASE/'data/runtime/place_catalog.json').read_text())
 for g in reg:
  places=[p for p in places if p['name']!=g['name']]+[g]
 save('data/runtime/place_catalog.json',places)
 # Keep all prior abstract depots; add a declared common abstract depot west of the museum proxy.
 a=json.loads((BASE/'configs/idealized_assumptions.json').read_text())
 import math
 lat,lon=reg[-1]['latitude'],reg[-1]['longitude'];lat0,lon0=a['projection']['origin_lat_lon']
 xy=[6371000*math.cos(math.radians(lat0))*math.radians(lon-lon0)-200,6371000*math.radians(lat-lat0)]
 a['sites'].append({'site_id':'DEV_B04','xy_m':xy,'real_eligibility':'unknown','study_eligible':True,'study_available':True})
 a['site_generation_rule']+='; B04 200m west of museum current proxy; identical for every arm, fixed before calls'
 save('configs/idealized_assumptions.json',a)
 save('results/source_supplement.json',{'retrieval_seconds':time.perf_counter()-start,'new_reports':4,'total_admitted_reports':len(docs),'new_geo_features':1,'historical_version_verified':False})
 print(json.dumps({'new_reports':4,'total_admitted':len(docs),'museum_proxy':[lat,lon],'abstract_sites':len(a['sites'])},ensure_ascii=False))

if __name__=='__main__':main()
