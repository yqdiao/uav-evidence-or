import city_cases as city, json, hashlib
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'docs/map'
original=json.loads((p/'cases.json').read_bytes())
seeds=[87139421,28967053,51409387,93671843]
seen={tuple(x['id'] for x in c['nodes']) for c in original['cases'] if c['n']==100}
out=[]
for design in ['random','cluster']:
 for seed in seeds:
  nodes=[{k:a[k] for k in ['id','lon','lat','names','zone']} for a in city.nodes(seed,design)]
  ids=tuple(x['id'] for x in nodes)
  assert ids not in seen and len(set(ids))==100
  seen.add(ids)
  out.append(dict(nodes=nodes,n=100,seed=seed,design=design,held=True,sha=hashlib.sha256(json.dumps(nodes,sort_keys=True).encode()).hexdigest()))
(p/'held.json').write_text(json.dumps(dict(cases=out,bases=original['bases'],winds=original['winds']),ensure_ascii=False,separators=(',',':')))
