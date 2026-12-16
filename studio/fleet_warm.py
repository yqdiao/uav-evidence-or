"""Matched feasible start for the two exact formulations."""
import numpy as np,highspy,time,math
from race_lbbd import seedplan
from campaign import write
import fleet_arc as arc

def encode(c,model,data,start):
    cost,integer,b,con=model;Z,ii,jj,meta=data;n=c['n']
    z,rows,value=start
    v=np.zeros(len(cost));v[Z[np.arange(3),z]]=1
    lookup=np.zeros((n,n),dtype=int);lookup[ii,jj]=np.arange(len(ii))
    eta=min([r['ub'] for r in rows],key=lambda t:t+10*sum(w['p']*max(0,r['ub']-t) for w,r in zip(c['winds'],rows)))
    for (s,f,x,r,L),q in zip(meta,rows,strict=True):
        a,u,late,dep,back,g,kidx,T,ends,loss,ex,E,mats=L
        v[E]=eta;v[loss]=q['ub'];v[ex]=max(0.,q['ub']-eta)
        for k,seq in enumerate(q['plan']):
            home=n+z[k];prev=home;tm=used=0.;t=mats[k][0]
            for h in seq:
                i=abs(h)-1
                if prev==home:v[s[i,k]]=1
                else:
                    v[x[lookup[prev,i]]]=1
                    if h<0:
                        v[r[i]]=1;tm+=t[prev,home];prev=home;used=0.
                tm+=t[prev,i];used+=t[prev,i]
                v[g[i,k]]=1;v[kidx[i]]=k
                v[a[i]]=tm;v[u[i]]=used;v[late[i]]=max(tm-2,0.)
                v[dep[i]]=t[home,i];v[back[i]]=t[i,home];prev=i
            if seq:v[f[prev,k]]=1
            v[ends[k]]=tm+t[prev,home]
        v[T]=max(v[ends])
    y=con.A@v
    err=float(max(0.,max(y-con.ub),max(con.lb-y),max(v-b.ub),-min(v),max(abs(v[integer==1]-np.rint(v[integer==1])))))
    assert err<1e-7 and abs(cost@v-value)<1e-7 and abs(arc.decode(c,data,v)['ub']-value)<1e-7
    return v,err

def trial(c,seconds,threads,file):
    seed=seedplan(c);z,rows,value=seed
    print('READY',flush=True)
    tic=time.monotonic()
    first=dict(initial=value,ub=value,lb=0.,z=z,plans=[r['plan'] for r in rows],status='START',end=0.)
    write(file,first)
    model,data=arc.build(c)
    v,err=encode(c,model,data,seed)
    cost,integer,b,con=model
    h=highspy.Highs()
    def accept(x):
        if x==highspy.HighsStatus.kError:raise RuntimeError('model')
    for key,x in [('threads',threads),('output_flag',False),('mip_rel_gap',0.),('random_seed',0)]:
        accept(h.setOptionValue(key,x))
    accept(h.addCols(len(cost),cost,np.zeros(len(cost)),b.ub,0,[],[],[]))
    idx=np.flatnonzero(integer).astype(np.int32)
    accept(h.changeColsIntegrality(len(idx),idx,integer[idx]))
    g=con.A
    accept(h.addRows(g.shape[0],con.lb,con.ub,g.nnz,g.indptr,g.indices,g.data))
    accept(h.setSolution(len(v),np.arange(len(v),dtype=np.int32),v))
    build=time.monotonic()-tic
    first.update(build=build,variables=len(v),binaries=len(idx),rows=g.shape[0],violation=err)
    write(file,first)
    if build>=seconds*.90:return
    accept(h.setOptionValue('time_limit',seconds*.9-build))
    accept(h.run());d=h.getInfo();sol=h.getSolution()
    st=h.getModelStatus();assert st in (highspy.HighsModelStatus.kOptimal,highspy.HighsModelStatus.kTimeLimit)
    v=dict(first)
    if d.primal_solution_status==2 and sol.value_valid:
        result=arc.decode(c,data,np.asarray(sol.col_value))
        if result['ub']<value:v.update(result)
    if math.isfinite(d.mip_dual_bound):v['lb']=max(0.,d.mip_dual_bound)
    assert v['lb']<=v['ub']+1e-6
    v.update(end=time.monotonic()-tic,status='OPTIMAL' if st==highspy.HighsModelStatus.kOptimal else 'LIMIT',start=first)
    write(file,v)
