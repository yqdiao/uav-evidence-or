"""Build the independent-layout layer without selecting a best timed run."""
from adaptive_init import SEEDS as NEW,ROOT,case,pf
SIZES=(100,)
from cooperative import checkpoint,Master
from map_archive import policy,holdjob,campaign
import json
def build():
    held=json.loads((ROOT.parent/'advances/field.json').read_bytes())
    train=json.loads((ROOT.parent/'advances/frozen.json').read_bytes())
    cases=[];results=[]
    with pf.pool(3) as pool:
        for seed in NEW:
            for n in SIZES:
                c,b,_,_=checkpoint(seed,n)
                assert pf.canonical_hash(case(n,seed))==pf.canonical_hash(c)
                assert c['winds']==train['winds'] and c['bases']==train['bases']
                m=Master(c['kinds'],c['capacity'],[w['p'] for w in c['winds']],.9,.5)
                plans={}
                for rows in b:
                    i=rows[0]['i'];m.apply(i,rows)
                    for r in rows:plans[i,r['o']]=r['plan']
                ps=[policy(m,plans,c,w) for w in (0.,.5)]
                nodes=campaign.points(seed)[0][:n]
                cases.append(dict(seed=seed,n=n,nodes=nodes,sha=pf.canonical_hash(c),policies=ps,independent=True,adaptive=True))
                for z in sorted(set(p['z'] for p in ps)):
                    out=list(pool.map(holdjob,[(c,z,w,j) for j,w in enumerate(held['winds'])],chunksize=5))
                    results.append(dict(seed=seed,n=n,z=z,loss=[r['ub'] for r in out],plans=[r['plan'] for r in out]))
                print(seed,n,len(results),flush=True)
    campaign.write(ROOT/'map.json',dict(cases=cases,results=results,windHash=pf.canonical_hash(held['winds'])))
if __name__=='__main__':build()
