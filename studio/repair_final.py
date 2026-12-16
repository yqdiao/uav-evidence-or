"""Extra feasible route search for any unresolved large instance."""
from intensify import *
def restore(c,rec,m,pool,save,blocks):
    for it in range(len(blocks),6):
        s=m.optimize()
        if pr.gap(s)<.09995:break
        i=s['best'];tic=time.monotonic()
        jobs=[(c,m.homes[i],rec[i],o,200+it,40) for o in range(len(m.p))]
        rows=list(pool.map(recover,jobs));m.refine(i,rows)
        for a,b in zip(rec[i],rows,strict=True):a.update(plan=b['plan'],ub=b['ub'])
        blocks.append(dict(i=i,rows=rows,seconds=time.monotonic()-tic,result=m.optimize()))
        save(blocks)
def recover(job):
    c,z,records,o,it,rep=job
    r=transfer((c,z,records,o))
    return move((c,z,r,it,rep))
def execute(folder,seed,pool):
    c,rec,m=load_case(folder,seed,100,['transfer','shuffle','focus','active','tail','close'])
    dest=folder/f'repair_{seed}_100.json';blocks=[]
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:
            m.refine(h['i'],h['rows'])
            for a,b in zip(rec[h['i']],h['rows'],strict=True):a.update(plan=b['plan'],ub=b['ub'])
    def save(b):
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=b))
        if b:print(seed,len(b),b[-1]['i'],round(pr.gap(m.optimize()),6),m.optimize()['ub'],round(b[-1]['seconds'],2),flush=True)
    restore(c,rec,m,pool,save,blocks)
    m.milp();save(blocks)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    with pf.pool(4) as pool:
        for seed in run.SEEDS:execute(a.out,seed,pool)
