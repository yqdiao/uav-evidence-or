"""Freeze once per study. Do not reuse outcomes in seed selection."""
from pathlib import Path
import sys,json,hashlib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import city_cases as city
root=here.parents[1]/'docs/map'
prev=[json.loads((root/(f+'.json')).read_bytes()) for f in ('cases','held','joint','portfolio','elite','audit')]
prev.append(json.loads((here.parent/'competition/cases.json').read_bytes()))
prior={frozenset(x['id'] for x in c['nodes']) for d in prev for c in d['cases'] if c['n']==100}
seeds=(19372189,42596821,62743093,95483077)
assert set(seeds).isdisjoint({c['seed'] for d in prev for c in d['cases']})
cases=[]
for design in ('random','cluster'):
 for seed in seeds:
  nodes=[{k:x[k] for k in ('id','lon','lat','names','zone')} for x in city.nodes(seed,design)]
  key=frozenset(x['id'] for x in nodes)
  assert len(key)==100 and key not in prior
  prior.add(key)
  assert [sum(x['zone']==j for x in nodes) for j in range(4)]==[40,25,15,20]
  cases.append(dict(nodes=nodes,n=100,seed=seed,design=design,
                    sha=hashlib.sha256(json.dumps(nodes,sort_keys=True).encode()).hexdigest()))
raw=json.dumps(dict(cases=cases,bases=prev[0]['bases'],winds=prev[0]['winds']),ensure_ascii=False,separators=(',',':')).encode()
for f in (here/'cases.json',root/'deficit.json'):
 if f.exists():assert raw==f.read_bytes()
 else:f.write_bytes(raw)
print(hashlib.sha256(raw).hexdigest())
