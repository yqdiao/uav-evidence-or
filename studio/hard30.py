"""Separate targeted continuation beyond the paper's supplementary search."""
from paper6_extra import *
from cooperative import tail
import json

def tighten(seed):
    x=read(OUT/f'long_{seed}_30.json.gz')
    c=x['instance'];m,plans,wit=state(x)
    for block in read(OUT/f'extra_{seed}_30.json.gz')['blocks']:
        i=block['i']
        m.refine(i,block['rows'])
        for r in block['rows']:plans[i,r['o']]=r['plan']
    dest=OUT.parent/'factorial'/f'hard_{seed}.json'
    old=m.optimize();seen=set();trials=[];tic=time.monotonic()
    for _ in range(6):
        s=m.optimize();i=s['master']
        if i in seen or gap(s)<.05:break
        seen.add(i)
        q=tail(m.theta[i],m.p,.9)
        rows=[dict(o=o,lb=float(m.theta[i,o]),ub=m.upper[i][o]) for o in range(30)]
        for o in sorted(range(30),key=lambda o:-(q[o]*.5+m.p[o])*(m.upper[i][o]-m.theta[i,o])):
            if (i,o) not in wit:continue
            w=wit[i,o][1];r=rows[o]
            if r['ub']-r['lb']<1e-5:continue
            args=c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o]
            for delta in [.018,.006]:
                target=min(r['ub'],r['lb']+delta)
                t=join(args,w['dual'],w['low'],target,1400000,True)
                trials.append(dict(i=i,o=o,trial=t))
                if t['done']:
                    r['lb']=max(r['lb'],t['lb'])
                    if t.get('ub',r['ub'])<r['ub']:plans[i,o]=t['plan'];r['ub']=t['ub']
                    break
        m.refine(i,rows)
        print(seed,i,gap(m.optimize()),flush=True)
    s=m.optimize();m.milp()
    for i in m.upper:
        for o in range(30):close(pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],plans[i,o]),m.upper[i][o])
    dest.write_text(json.dumps(dict(before=old,after=s,sha=x['sha'],seconds=time.monotonic()-tic,trials=trials)))
if __name__=='__main__':
    for seed in (4253,6827):tighten(seed)
