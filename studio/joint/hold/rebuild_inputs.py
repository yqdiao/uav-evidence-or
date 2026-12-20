"""Check the archived input against the frozen street network without loading the full application."""
from pathlib import Path
import json,hashlib
import numpy as np
here=Path(__file__).resolve().parent
net=json.loads((here.parents[1]/'macau/network.json').read_bytes())
assert net['source']=='3480980c41945d2646f76de3d2e28a9a8359e4d278c3c9370a38f4432d72544b'
def local(g):
    return (round((g['lon']-113.53)*103083,3),round((g['lat']-22.18)*111320,3))
def zone(g):
    y,x=g['lat'],g['lon']
    if y>=22.175:return 0
    if y>=22.15:return 1
    if x<113.55 and y<22.139:return None
    if y>=22.135 and x<=113.58:return 2
    return 3
pools=[[] for _ in range(4)]
seen=set()
for g in net['intersections']:
    j=zone(g)
    if j is None or local(g) in seen:continue
    seen.add(local(g))
    pools[j].append(dict(g,zone=j))
def layout(seed,design):
    rng=np.random.default_rng(seed)
    groups=[]
    for b in pools:
        order=rng.permutation(len(b))
        if design=='cluster':
            xy=np.array([local(g) for g in b])
            d=np.linalg.norm(xy[:,None,:]-xy[order[:2]],axis=2).min(axis=1)
            order=np.argsort(d,kind='stable')
        groups.append([b[j] for j in order])
    out=[];prev=[0]*4
    for q in [[4,2,2,2],[8,5,3,4],[12,7,5,6],[20,12,8,10],[40,25,15,20]]:
        for group,s,t in zip(groups,prev,q):out.extend(group[s:t])
        prev=q
    return [{k:x[k] for k in ('id','lon','lat','names','zone')} for x in out]
source=here.parents[2]/'docs/map'
older=[json.loads((source/(f+'.json')).read_bytes()) for f in ('cases','held','joint','portfolio','elite','audit')]
older.extend(json.loads((here.parents[1]/d/'cases.json').read_bytes()) for d in ('competition','deficit','joint'))
old={frozenset(x['id'] for x in c['nodes']) for d in older for c in d['cases'] if c['n']==100}
oldseeds={c['seed'] for d in older for c in d['cases']}
cases=json.loads((here/'cases.json').read_bytes())
seeds=[int.from_bytes(hashlib.sha256(f'joint-check:{i}'.encode()).digest()[:4],'big')>>1 for i in range(4)]
assert [(c['design'],c['seed']) for c in cases['cases']]==[(d,s) for d in ('random','cluster') for s in seeds]
assert all(cases[k]==older[0][k] for k in ('bases','winds'))
for c in cases['cases']:
    a=layout(c['seed'],c['design'])
    assert c['nodes']==a and c['seed'] not in oldseeds
    assert c['sha']==hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest()
    key=frozenset(x['id'] for x in a)
    assert len(key)==100 and key not in old
    old.add(key)
print(net['attribution'],'| 8 unique 100-point layouts, all IDs, ordering, coordinates, winds and digests match.')
