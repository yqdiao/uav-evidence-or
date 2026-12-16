"""Small dual steps with longer search for layouts left open by fixed multipliers."""
from intensify import *
def price(job):
    c,z,r,u,lb,steps,budget,width=job
    o=r['o'];args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    a=stabilize(args,u,r['plan'],lb,steps,budget,width=width)
    return dict(a,o=o,plan=r['plan'],ub=r['ub'])
def finish(c,rec,m,pool,blocks,save):
    for it,(steps,budget,width) in enumerate([(12,29000,.052),(10,65000,.036)]):
        seen={h['i'] for h in blocks if h['it']==it}
        for _ in range(len(m.upper)-len(seen)):
            i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
            if score(m.theta[i],m.p,*m.risk)['value']>=m.optimize()['ub']*.9002:break
            seen.add(i);tic=time.monotonic()
            rows=list(pool.map(price,[(c,m.homes[i],r,r['u'],float(m.theta[i,o]),steps,budget,width) for o,r in enumerate(rec[i])]))
            m.refine(i,rows)
            for a,r in zip(rec[i],rows,strict=True):
                if r['witness']:a['u']=r['witness']['dual']
            blocks.append(dict(i=i,it=it,budget=budget,rows=rows,seconds=time.monotonic()-tic,result=m.optimize()))
            save(blocks)
        if pr.gap(m.optimize())<.10:break
def execute(folder,seed,pool):
    c,rec,m=load_case(folder,seed,100,['transfer','shuffle','focus','active','tail','close'])
    dest=folder/f'last_{seed}_100.json'
    def update(h):
        for r in h['rows']:
            if r['witness']:rec[h['i']][r['o']]['u']=r['witness']['dual']
    for name in ['boost','focus','active','tail','close']:
        for h in read(folder/f'{name}_{seed}_100.json')['blocks']:update(h)
    blocks=[]
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);update(h)
    def save(b):
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=b))
        if b:print(seed,len(b),b[-1]['i'],round(pr.gap(m.optimize()),6),round(b[-1]['seconds'],2),flush=True)
    finish(c,rec,m,pool,blocks,save)
    m.milp();save(blocks)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    with pf.pool(6) as pool:
        for seed in run.SEEDS:execute(a.out,seed,pool)
