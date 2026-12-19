"""From studio: python macau/build_scene.py path/to/macau-260101.osm.pbf"""
import json,hashlib,osmium,sys,re
from pathlib import Path
from shapely.geometry import Polygon
p=Path(sys.argv[1])
assert hashlib.sha256(p.read_bytes()).hexdigest()==json.load(open('macau/source.json'))['sha256']
def xy(lat,lon):return [round((lon-113.53)*103083),round((lat-22.18)*111320)]
def write(path,obj):Path('../docs/map/'+path+'.json').write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')
blocks=[]
for f in osmium.FileProcessor(str(p)).with_locations():
 if f.type_str()!='w' or f.tags.get('building','no')=='no':continue
 ring=[xy(n.lat,n.lon) for n in f.nodes if n.location.valid()]
 if len(ring)<4 or ring[0]!=ring[-1]:continue
 poly=Polygon(ring)
 if not poly.is_valid or poly.area<28:continue
 lat=poly.centroid.y/111320+22.18;lon=poly.centroid.x/103083+113.53
 if not(22.10<lat<22.22 and 113.52<lon<113.60):continue
 height=f.tags.get('height','').strip().rstrip('m').strip()
 levels=f.tags.get('building:levels','')
 def valid(v):return re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',v)
 h=float(height) if valid(height) else -float(levels)*3 if valid(levels) else 0
 if abs(h)>400:h=0
 blocks.append([round(poly.centroid.x),round(poly.centroid.y),round(h),[[round(x),round(y)] for x,y in list(poly.simplify(1.2).exterior.coords)[:-1]]])
print(len(blocks),sum(x[2]>0 for x in blocks),sum(x[2]<0 for x in blocks))
write('buildings',blocks)
d=json.load(open('macau/basemap.json'))
write('ground',{k:[[xy(*pt) for pt in r] for r in d[k]] for k in ['coast','green','minor','water','major']})
a=json.load(open('city/map.json'))
for c in a['cases']:
 del c['held']
 for r in c['policies']:del r['test']
a['winds']=json.load(open('advances/frozen.json'))['winds']
write('cases',a)
Path('../docs/map/photos.json').write_bytes(Path('photos.json').read_bytes())
