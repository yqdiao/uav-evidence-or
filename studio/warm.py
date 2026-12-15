"""Warm-start a complete HiGHS MILP. Validate the proposed vector against every row."""
import json,math,time,argparse
from pathlib import Path
import numpy as np
import highspy
import campaign as run,engine,paper_solver
import shared_milp as arc

def encode(model,info,p):
    cost,integer,b,con=model
    c,y,src,dst,meta=info
    n=len(c['targets']);z=p['z']
    v=np.zeros(len(cost))
    v[y[z]]=1
    ws=c['winds']
    objective=run.risk(p['loss'],[dict(p=w['prob']) for w in ws],c['risk_weight'])
    eta=min(p['loss'],key=lambda x:x+sum(w['prob']*max(0,q-x) for q,w in zip(p['loss'],ws))/(1-c['alpha']))
    lookup=np.zeros((n,n),np.int32);lookup[src,dst]=np.arange(len(src))
    for (s,f,x,r,t,L),rs,val in zip(meta,p['routes'],p['loss']):
        v[L['L']]=val;v[L['eta']]=eta
        if L['ex'] is not None:v[L['ex']]=max(0,val-eta)
        for k,h in enumerate(z):
            home=n+h;tm=0;prev=None
            for a,path in rs:
                if a!=k:continue
                at=home;used=0.
                for i in path:
                    if prev is None:v[s[i,h]]=1
                    else:
                        v[x[lookup[prev,i]]]=1
                        if at==home:v[r[i]]=1
                    v[L['z'][i,h]]=1;v[L['home'][i]]=h
                    v[L['depart'][i]]=t[home,i];v[L['inward'][i]]=t[i,home]
                    used+=t[at,i];tm+=t[at,i]
                    v[L['u'][i]]=used;v[L['a'][i]]=tm;v[L['late'][i]]=max(0,tm-2)
                    at=prev=i
                tm+=t[at,home]
            if prev is not None:v[f[prev,h]]=1
            v[L['ends'][h]]=tm
        v[L['T']]=max(v[L['ends']])
    a=con.A@v
    violation=float(max(0,np.max(a-con.ub),np.max(con.lb-a),np.max(v-b.ub),-np.min(v),np.max(abs(v[integer==1]-np.rint(v[integer==1])))))
    if violation>1e-7 or abs(cost@v-objective['value'])>1e-7:raise ArithmeticError(('invalid start',violation))
    result=arc.decode(info,v)
    assert abs(result['value']-objective['value'])<1e-7
    return v,violation

def solve(n,seed,limit,folder,cold=False):
    path=run.OUT/'training.json'
    old=json.loads(path.read_bytes())
    c=next(a for a in old['cases'] if a['n']==n and a['seed']==seed)
    p=c['patterns'][c['policies'][1]['index']]
    pts=[run.local(a) for a in c['nodes']]
    tic=time.perf_counter()
    model,info=arc.build(pts,old['winds'])
    if not cold:v,viol=encode(model,info,p)
    cost,integer,b,con=model
    h=highspy.Highs()
    def accept(status):
        if status==highspy.HighsStatus.kError:raise RuntimeError('HiGHS rejected model')
    for name,val in [('output_flag',False),('threads',1),('mip_rel_gap',0.),('random_seed',0)]:
        accept(h.setOptionValue(name,val))
    accept(h.addCols(len(cost),cost,np.zeros(len(cost)),b.ub,0,[],[],[]))
    idx=np.flatnonzero(integer).astype(np.int32)
    accept(h.changeColsIntegrality(len(idx),idx,integer[idx]))
    g=con.A
    accept(h.addRows(g.shape[0],con.lb,con.ub,g.nnz,g.indptr,g.indices,g.data))
    if not cold:accept(h.setSolution(len(v),np.arange(len(v),dtype=np.int32),v))
    build=time.perf_counter()-tic
    accept(h.setOptionValue('time_limit',max(.01,limit-build)))
    accept(h.run())
    elapsed=time.perf_counter()-tic
    detail=h.getInfo();sol=h.getSolution()
    best=arc.decode(info,np.asarray(sol.col_value)) if sol.value_valid and detail.primal_solution_status==2 else None
    st=h.getModelStatus()
    if st not in (highspy.HighsModelStatus.kOptimal,highspy.HighsModelStatus.kTimeLimit):raise ArithmeticError(str(st))
    bound=detail.mip_dual_bound
    if not math.isfinite(bound):bound=None
    start=c['policies'][1]['ub'] if cold else float(cost@v)
    if bound is not None and bound>start+1e-6:raise ArithmeticError('invalid dual bound')
    if not cold and best and best['value']>start+1e-6:raise ArithmeticError('lost start')
    record=dict(n=n,seed=seed,version=h.version(),limit=limit,archived_ub=None if cold else start,max_violation=None if cold else viol,
        instance=paper_solver.canonical_hash(info[0]),sha256=engine.digest(path.read_bytes()),wall_s=elapsed,
        build_s=build,nodes=detail.mip_node_count,lb=bound,ub=best and best['value'],solution=best,
        status='OPTIMAL_TOL' if st==highspy.HighsModelStatus.kOptimal else 'LIMIT')
    folder.mkdir(exist_ok=True,parents=True)
    run.write(folder/f'n{n}_s{seed}.json',record)
    print({k:v for k,v in record.items() if k not in ('solution','instance','sha256')},flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--n',type=int,default=30)
    a.add_argument('--seed',type=int,default=42)
    a.add_argument('--limit',type=int,default=60)
    a.add_argument('--cold',action='store_true')
    a.add_argument('--out',type=Path)
    x=a.parse_args()
    solve(x.n,x.seed,x.limit,x.out or arc.OUT/('matched' if x.cold else 'warm'),x.cold)
