"""Preselected spatial replication. No outcome or new wind is used in layout choice."""
from pathlib import Path
import sys, json, hashlib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import city_cases as city
root=here.parents[1]/'docs'/'map'
prev=[json.loads((root/(f+'.json')).read_text()) for f in ('cases','held','joint','portfolio','elite','audit')]
prior={frozenset(x['id'] for x in c['nodes']) for d in prev for c in d['cases'] if c['n']==100}
seeds=(34608137,51629087,68410529,86372923)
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
(here/'cases.json').write_text(json.dumps(dict(cases=cases,bases=prev[0]['bases'],winds=prev[0]['winds']),
                                      ensure_ascii=False,separators=(',',':')))
