"""Build named segments and shared nodes. Coordinates EPSG:4326, length in local metres."""
from pathlib import Path
from collections import defaultdict
import json, hashlib, math, sys, re
import osmium

root=Path(__file__).resolve().parent
pbf=Path(sys.argv[1])
meta=json.loads((root/'source.json').read_text())
if hashlib.sha256(pbf.read_bytes()).hexdigest()!=meta['sha256']:raise ValueError('wrong snapshot')
nodes=defaultdict(set)
coords={}
ways=[]
stops=[]
for f in osmium.FileProcessor(str(pbf)).with_locations():
    k=f.type_str()
    if k not in ('n','w'):continue
    name=f.tags.get('name:zh') or f.tags.get('name','').split(' ')[0]
    name=re.split('[（(]',name)[0].strip()
    if not name or not re.search('[一-龥]',name):continue
    if k=='n' and f.tags.get('highway')=='bus_stop' and ('栢港' in name or '十六浦' in name):
        stops.append(dict(name=name,osm='n'+str(f.id),lon=f.location.lon,lat=f.location.lat))
    if k!='w' or not f.tags.get('highway') or f.tags['highway'] in ('proposed','construction'):continue
    pts=[(p.ref,p.lon,p.lat) for p in f.nodes if p.location.valid()]
    if len(pts)<2 or len(pts)!=len(f.nodes) or any(not(113.52<=x<=113.603 and 22.104<=y<=22.224) for i,x,y in pts):continue
    for i,x,y in pts:
        nodes[i].add(name)
        coords[i]=(x,y)
    ways.append((f.id,name,[i for i,x,y in pts]))
cross=[dict(id='n'+str(i),names=sorted(v),lon=coords[i][0],lat=coords[i][1]) for i,v in sorted(nodes.items()) if len(v)>1]
segs=[]
for i,name,path in ways:
    j=0
    for m in range(1,len(path)):
        if m!=len(path)-1 and len(nodes[path[m]])==1:continue
        line=[coords[u] for u in path[j:m+1]]
        length=sum(math.hypot((x-xx)*103083,(y-yy)*111320) for (x,y),(xx,yy) in zip(line,line[1:]))
        if length>.1:
            segs.append(dict(id=f'w{i}:{j}-{m}',name=name,line=line,ends=[path[j],path[m]],metres=round(length,2)))
        j=m
data=dict(source=meta['sha256'],attribution=meta['attribution'],stops=stops,intersections=cross,segments=segs)
(root/'network.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
print(len(cross),len(segs),stops)
