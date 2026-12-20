"""Freeze once per study. Do not reuse outcomes in seed selection."""
from pathlib import Path
import sys,json,hashlib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]))
import city_cases as city
root=here.parents[2]/'docs/map'
prev=[json.loads((root/(f+'.json')).read_bytes()) for f in ('cases','held','joint','portfolio','elite','audit')]
prev.extend(json.loads((here.parents[1]/d/'cases.json').read_bytes()) for d in ('competition','deficit','joint'))
prior={frozenset(x['id'] for x in c['nodes']) for d in prev for c in d['cases'] if c['n']==100}
# First 31 bits of four distinct labels. No tuning or resampling after evaluation.
seeds=tuple(int(hashlib.sha256(f'joint-check:{i}'.encode()).hexdigest()[:8],16)>>1 for i in range(4))
print('joint-check seeds',seeds)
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
f=here/'cases.json'
if f.exists():assert raw==f.read_bytes()
else:f.write_bytes(raw)
print(hashlib.sha256(raw).hexdigest())
