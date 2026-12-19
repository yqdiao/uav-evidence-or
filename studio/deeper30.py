"""Focus on surviving gap of 6827. Keep full provenance of additional thresholds."""
from hard30 import *
def deeper(check=False):
    seed=6827
    x=read(OUT/f'long_{seed}_30.json.gz');c=x['instance'];m,plans,wit=state(x)
    for block in read(OUT/f'extra_{seed}_30.json.gz')['blocks']:
        i=block['i'];m.refine(i,block['rows'])
        for r in block['rows']:plans[i,r['o']]=r['plan']
    folder=OUT.parent/'factorial'
    data=json.loads((folder/'hard_6827.json').read_bytes())
    def update(i,o,t):
        rows=[dict(o=k,lb=float(m.theta[i,k]),ub=m.upper[i][k]) for k in range(30)]
        if t['done']:
            r=rows[o];r['lb']=max(r['lb'],t['lb'])
            if t.get('ub',r['ub'])<r['ub']:plans[i,o]=t['plan'];r['ub']=t['ub']
            m.refine(i,rows)
    for a in data['trials']:update(a['i'],a['o'],a['trial'])
    close(m.optimize()['lb'],data['after']['lb'])
    out=folder/'deep_6827.json'
    tic=time.monotonic();seen=set();trials=[]
    for _ in range(6):
        s=m.optimize();i=s['master']
        if gap(s)<.05 or i in seen:break
        seen.add(i)
        q=tail(m.theta[i],m.p,.9)
        for o in sorted(range(30),key=lambda j:-(m.p[j]+.5*q[j])*(m.upper[i][j]-m.theta[i,j])):
            if m.optimize()['master']!=i or gap(m.optimize())<.05:break
            if (i,o) not in wit:continue
            w=wit[i,o][1];lb=float(m.theta[i,o]);ub=m.upper[i][o]
            if ub-lb<1e-4:continue
            args=c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o]
            for bump in (.010,.003):
                t=join(args,w['dual'],w['low'],min(ub,lb+bump),3200000,True)
                trials.append(dict(i=i,o=o,trial=t))
                if t['done']:
                    update(i,o,t);break
        print(i,gap(m.optimize()),flush=True)
    m.milp()
    for i in m.upper:
        for o in range(30):close(pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],plans[i,o]),m.upper[i][o])
    if check:assert json.loads(out.read_bytes())['trials']==trials
    else:out.write_text(json.dumps(dict(sha=x['sha'],trials=trials,after=m.optimize(),seconds=time.monotonic()-tic)))
if __name__=='__main__':
    import sys
    deeper('--check' in sys.argv)
