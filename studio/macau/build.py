"""Rebuild the retrospective OSM index from a pinned Macau extract."""
import sys, re, json, math, hashlib
from pathlib import Path
from collections import defaultdict
import osmium
from opencc import OpenCC

dest = Path(__file__).resolve().parent
src = Path(sys.argv[1])
checksum = hashlib.sha256(src.read_bytes()).hexdigest()
manifest = dest/'source.json'
if manifest.exists() and json.loads(manifest.read_text())['sha256'] != checksum:
    raise ValueError('OSM snapshot changed')
converter = OpenCC('t2s')
roads = defaultdict(list)
poi = []
def make(kind, name, group):
    pts=[p for g in group for p in g[1]]
    x=sum(p[0] for p in pts)/len(pts)
    y=sum(p[1] for p in pts)/len(pts)
    lon,lat=min(pts,key=lambda p: ((p[0]-x)*.927)**2+(p[1]-y)**2)
    names=sorted({name,converter.convert(name)}|{g[2] for g in group if g[2]})
    radius=max(math.hypot((a-lon)*103083,(b-lat)*111320) for a,b in pts)
    return dict(kind=kind,name=name,aliases=names,lon=lon,lat=lat,radius_m=round(radius,1),osm=[g[0] for g in group])
for f in osmium.FileProcessor(str(src)).with_locations():
    typ=f.type_str()
    if typ not in ('n','w'):continue
    tags=f.tags
    name=tags.get('name:zh') or tags.get('name','').split(' ')[0]
    name=re.split('[（(]',name)[0].strip()
    if not name or not re.search('[一-龥]',name):continue
    road=typ=='w' and tags.get('highway') and tags['highway'] not in ('construction','proposed')
    if not road and not (tags.get('amenity') or tags.get('building') or tags.get('tourism') or tags.get('place') or tags.get('leisure') or '泵' in name):continue
    nodes=[f.location] if typ=='n' else [n.location for n in f.nodes]
    pts=[(p.lon,p.lat) for p in nodes if p.valid() and 113.52<=p.lon<=113.603 and 22.104<=p.lat<=22.224]
    if not pts:continue
    item=(typ+str(f.id),pts,tags.get('name:pt',''))
    if road:roads[name].append(item)
    else:poi.append(make('poi',name,[item]))
entries=[make('road',name,group) for name,group in sorted(roads.items())]+poi
def save(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
save(dest/'gazetteer.json',entries)
save(manifest,dict(url='https://download.geofabrik.de/asia/china/macau-260101.osm.pbf',
   sha256=checksum,attribution='© OpenStreetMap contributors, ODbL 1.0',roads=len(roads),poi=len(poi),
   gazetteer_sha256=hashlib.sha256((dest/'gazetteer.json').read_bytes()).hexdigest()))
print(manifest.read_text())
for r in entries:
 if r['name'] in ['十月初五日街','巴素打爾古街','下環街','內港北雨水泵站','內港南雨水泵房','羅理基博士大馬路','孫逸仙博士圓形地','戴紳禮街']:print(str(r)[:158])
