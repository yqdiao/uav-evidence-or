import city_cases as city, json, hashlib
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'docs/map'
original=json.loads((p/'cases.json').read_bytes())
seeds=[25635455, 87362815, 14551399, 11074198]
seen={frozenset(x['id'] for x in c['nodes']) for c in original['cases']+json.loads((p/'joint.json').read_bytes())['cases']+json.loads((p/'held.json').read_bytes())['cases'] if c['n']==100}
out=[]
for design in ['random','cluster']:
 for seed in seeds:
  nodes=[{k:a[k] for k in ['id','lon','lat','names','zone']} for a in city.nodes(seed,design)]
  ids=frozenset(x['id'] for x in nodes)
  assert ids not in seen and len(set(ids))==100
  seen.add(ids)
  out.append(dict(nodes=nodes,n=100,seed=seed,design=design,held=True,portfolio=True,sha=hashlib.sha256(json.dumps(nodes,sort_keys=True).encode()).hexdigest()))
(p/'portfolio.json').write_text(json.dumps(dict(cases=out,bases=original['bases'],winds=original['winds']),ensure_ascii=False,separators=(',',':')))
