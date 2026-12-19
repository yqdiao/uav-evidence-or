"""Post-hoc 100-point study. Keep separate from all paired comparisons."""
from phase_run import *
from cooperative import Master,checkpoint,tail,stabilize
from frontier_close import reprice
from map_archive import policy
import json
def narrow(job):
    c,z,o,center,plan,lb=job
    args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    cap=4200
    r=stabilize(args,center,plan,lb,12,cap,width=.012,history=[])
    r.pop('pool')
    if r['witness']:
        q=reprice((c,z,dict(o=o,plan=[],ub=0.),r['witness'],cap))
        assert abs(q['lb']-r['lb'])<1e-7
        assert min(r['witness']['dual'][100:])>=0 and abs(sum(r['witness']['dual'][100:])-.07)<1e-9
    return dict(o=o,budget=cap,**r)
def run(seed,pool,replay=False):
    c,b,_,digest=checkpoint(seed,100)
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],c['capacity'],p,.9,.5)
    plans={};u={}
    for rows in b:
        i=rows[0]['i'];m.apply(i,rows)
        for r in rows:
            plans[i,r['o']]=r['plan'];u[i,r['o']]=r['affine']['dual']
    path=ROOT/f'run_{seed}_100_1_both3.json.gz'
    x=read(path)
    assert x['checksum']==digest
    for step,batch in zip(x['trace'][1:],x['updates'],strict=True):
        if step['t']>300:break
        for j,r in zip(step['jobs'],batch,strict=True):
            i,o=j['i'],j['o']
            if j['role']=='LB' and r['witness']:
                m.theta[i,o]=max(m.theta[i,o],r['lb']-1e-9)
                u[i,o]=r['witness']['dual']
            elif j['role']=='UB' and r['ub']<m.upper[i][o]:
                plans[i,o]=r['plan'];m.upper[i][o]=r['ub']
        s=m.optimize()
        assert max(abs(s[k]-step[k]) for k in ['lb','ub'])<1e-7
    dest=ROOT/f'extra_{seed}.json.gz'
    old=read(dest) if replay else None
    start=time.monotonic();init=m.optimize();blocks=[];count={}
    for it in range(30):
        s=m.optimize()
        if 1-s['lb']/s['ub']<.10:break
        i=s['master'];q=tail(m.theta[i],p,.9)
        def priority(o):
            return (p[o]+.125*q[o])*(m.upper[i][o]-m.theta[i,o])/(1+count.get((i,o),0))
        order=sorted(range(len(p)),key=priority,reverse=True)[:6]
        jobs=[(c,m.homes[i],o,u[i,o],plans[i,o],float(m.theta[i,o])) for o in order]
        if replay:
            block=old['blocks'][it];rows=block['rows']
            assert i==block['i'] and order==[r['o'] for r in rows]
            for r in rows:
                if not r['witness']:continue
                a=reprice((c,m.homes[i],dict(o=r['o'],plan=[],ub=0.),r['witness'],r['budget']))
                assert abs(a['lb']-r['lb'])<1e-7
        else:rows=list(pool.map(narrow,jobs))
        for r in rows:
            o=r['o'];count[i,o]=count.get((i,o),0)+1
            if r['witness']:
                u[i,o]=r['witness']['dual']
                m.theta[i,o]=max(m.theta[i,o],r['lb']-1e-9)
            assert m.theta[i,o]<=m.upper[i][o]+1e-7
        blocks.append(dict(i=i,rows=rows,lb=m.optimize()['lb']))
    result=policy(m,plans,c,.5)
    assert abs(m.milp()['value']-result['lb'])<1e-6
    obj=dict(parent=hashlib.sha256(path.read_bytes()).hexdigest(),start=init,blocks=blocks,policy=result,wall=time.monotonic()-start)
    if replay:
        assert obj['parent']==old['parent'] and abs(result['lb']-old['policy']['lb'])<1e-7
    else:save(dest,obj)
    print(seed,init['lb'],result['lb'],result['ub'],result['gap'],obj['wall'],flush=True)
if __name__=='__main__':
    with pf.pool(4) as pool:
        for seed in NEW:run(seed,pool,'--verify' in sys.argv)
