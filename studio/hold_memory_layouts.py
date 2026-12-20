"""Four preselected, new spatial seeds. No parameter selection on these results."""
import json, hashlib
from pathlib import Path
import city_cases as city

root=Path(__file__).resolve().parents[1]/'docs'/'map'
previous=[json.loads((root/(f+'.json')).read_bytes()) for f in ('cases','held','joint','portfolio','elite')]
prior={frozenset(x['id'] for x in c['nodes']) for d in previous for c in d['cases'] if c['n']==100}
seeds=(23907183,47836191,74530927,91304827)
assert set(seeds).isdisjoint({c['seed'] for d in previous for c in d['cases']})
cases=[]
for design in ('random','cluster'):
    for seed in seeds:
        nodes=[{k:x[k] for k in ('id','lon','lat','names','zone')} for x in city.nodes(seed,design)]
        key=frozenset(x['id'] for x in nodes)
        assert len(key)==100 and key not in prior
        prior.add(key)
        cases.append(dict(nodes=nodes,n=100,seed=seed,design=design,held=True,audit=True,
                          sha=hashlib.sha256(json.dumps(nodes,sort_keys=True).encode()).hexdigest()))
(root/'audit.json').write_text(json.dumps(dict(cases=cases,bases=previous[0]['bases'],winds=previous[0]['winds']),
                                          ensure_ascii=False,separators=(',',':')))
