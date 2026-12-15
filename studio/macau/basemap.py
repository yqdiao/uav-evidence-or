"""Offline schematic map. Never tiles. OpenStreetMap contributors, ODbL 1.0."""
import json,hashlib,sys
from pathlib import Path
import osmium
from shapely.geometry import LineString,Polygon

out=Path(__file__).resolve().parent
meta=json.loads((out/'source.json').read_bytes())
p=Path(sys.argv[1])
if hashlib.sha256(p.read_bytes()).hexdigest()!=meta['sha256']:raise ValueError('snapshot')
data=dict(attribution=meta['attribution'],source=meta['sha256'],water=[],green=[],major=[],minor=[],coast=[],labels=[])
for f in osmium.FileProcessor(str(p)).with_locations():
    tag=f.tags
    if f.type_str()=='n':
        name=tag.get('name:zh')
        if tag.get('place')=='quarter' and name and len(name)<=5:
            data['labels'].append([name,f.location.lat,f.location.lon])
        continue
    if f.type_str()!='w':continue
    if tag.get('natural')=='coastline':kind='coast'
    elif tag.get('natural')=='water':kind='water'
    elif tag.get('landuse') in ('forest','grass') or tag.get('leisure') in ('park','garden') or tag.get('natural')=='wood':kind='green'
    elif tag.get('highway') in ('primary','secondary','trunk','motorway','tertiary','primary_link','secondary_link'):kind='major'
    elif tag.get('highway') in ('residential','unclassified','living_street','pedestrian','service'):kind='minor'
    else:continue
    xy=[(v.lat,v.lon) for v in f.nodes if v.location.valid()]
    if len(xy)<2:continue
    if kind in ('water','green') and (len(xy)<4 or xy[0]!=xy[-1] or Polygon(xy).area<.00000003):continue
    line=LineString(xy).simplify(.000015,preserve_topology=False)
    data[kind].append([[round(a,6),round(b,6)] for a,b in line.coords])
(out/'basemap.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
print({k:len(v) for k,v in data.items()})
