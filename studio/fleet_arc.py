"""Deterministic equivalent. One binary arc per ordered target pair and scenario."""
import time,math
import numpy as np
from scipy.optimize import milp
from shared_milp import Matrix
import parallel_fleet as pf
from mixed_master import score,layouts
import warnings

def build(c):
    pf.validate(c)
    n=c['n'];m=len(c['kinds']);b=len(c['bases'])
    assert n>=2 and len(set(tuple(p) for p in c['pts']))==n and c['kinds']==[0,0,1]
    mdl=Matrix();V=mdl.var;row=mdl.rows;inf=np.inf
    Z=V((m,b),bit=True)
    row(1,1,(Z,1));row(-inf,np.array(c['capacity']),(Z.T,1))
    row(-inf,0,(Z[0:1],np.arange(b)[None,:]),(Z[1:2],-np.arange(b)[None,:]))
    eta=V(1,.5);ii,jj=np.where(~np.eye(n,dtype=bool));order=np.argsort(jj,kind='stable')
    meta=[]
    for w in c['winds']:
        mats=[pf.mix.matrix(c['pts'],c['bases'],w,h) for h in c['kinds']]
        H=2*n*max(t.max() for t,_ in mats)+1.e-6;B=max(l for t,l in mats)
        a=V(n,hi=H);u=V(n,hi=B);late=V(n,hi=H)
        dep=V(n,hi=B);back=V(n,hi=B)
        f=V((n,m),bit=True);s=V((n,m),bit=True);g=V((n,m),bit=True)
        kidx=V(n,hi=m-1);r=V(n,bit=True);x=V(len(ii),bit=True)
        T=V(1,hi=H);ends=V(m,hi=H);loss=V(1,w['p']);ex=V(1,w['p']*5)
        row(0,inf,(ex,1),(eta,1),(loss,-1))
        row(0,0,(loss,1),(T,-.07),(late[None,:],-.07/n),(ends[None,:],-.015))
        row(0,inf,(T,1),(ends,-1))
        row(-2,inf,(late,1),(a,-1));row(0,inf,(a,1),(u,-1));row(0,inf,(u,1),(dep,-1))
        row(1,1,(g,1));row(0,0,(kidx,1),(g,-np.arange(m)[None,:]))
        row(1,1,(s,1),(x[order].reshape(n,n-1),1));row(1,1,(f,1),(x.reshape(n,n-1),1))
        row(0,0,(s.T,1),(f.T,-1));row(-inf,1,(s.T,1));row(-inf,1,(s,1),(r,1))
        for k,(t,L) in enumerate(mats):
            row(-inf,0,(s[:,k],1),(g[:,k],-1));row(-inf,0,(f[:,k],1),(g[:,k],-1))
            # For assigned targets depart/back are bounded below by the selected home legs.
            for v,legs in [(dep,t[n:,:n].T),(back,t[:n,n:])]:
                M=legs.max()+1.e-7
                row(-M,inf,(v,1),(np.broadcast_to(Z[k],(n,b)),-legs),(g[:,k],-M))
            row(-inf,2*B,(u,1),(back,1),(g[:,k],2*B-L))
            row(-H-B,inf,(ends[k],1),(a,-1),(back,-1),(g[:,k],-H-B))
        # Aircraft labels cannot decrease along arcs. Equal start and end totals
        # imply equality on every arc. Positive times exclude disconnected cycles.
        row(1-m,inf,(kidx[jj],1),(kidx[ii],-1),(x,1-m))
        d0=mats[0][0][ii,jj];d1=mats[2][0][ii,jj]
        row(-H,inf,(a[jj],1),(a[ii],-1),(x,-H-d0),(g[ii,2],d0-d1))
        row(-B,inf,(u[jj],1),(u[ii],-1),(x,-B-d0),(g[ii,2],d0-d1),(r[jj],B+d0))
        M=H+2*B
        row(-2*M,inf,(a[jj],1),(a[ii],-1),(back[ii],-1),(dep[jj],-1),(x,-M),(r[jj],-M))
        meta.append((s,f,x,r,(a,u,late,dep,back,g,kidx,T,ends,loss,ex,eta,mats)))
    return mdl.pack(),(Z,ii,jj,meta)

def decode(c,data,q):
    Z,ii,jj,meta=data;z=np.argmax(q[Z],axis=1).tolist()
    assert tuple(z) in layouts(c['kinds'],c['capacity'])
    plans=[];loss=[]
    for w,(s,f,x,r,_) in zip(c['winds'],meta,strict=True):
        use=q[x]>.5;succ=dict(zip(ii[use].tolist(),jj[use].tolist()));plan=[]
        for k in range(3):
            a=np.flatnonzero(q[s[:,k]]>.5).tolist();seq=[]
            assert len(a)<=1
            while a:
                j=a.pop()
                seq.append(-(j+1) if not seq or q[r[j]]>.5 else j+1)
                if j in succ:a.append(succ.pop(j))
                else:assert q[f[j,k]]>.5
            plan.append(seq)
        assert not succ
        loss.append(pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,plan));plans.append(plan)
    return dict(z=z,plans=plans,loss=loss,ub=score(loss,[w['p'] for w in c['winds']],.9,.5)['value'])

def solve(c,seconds,threads=1):
    tic=time.monotonic()
    (cost,ints,bounds,constraint),data=build(c)
    built=time.monotonic()-tic
    rec=dict(build=built,variables=len(cost),binaries=int(ints.sum()),rows=constraint.A.shape[0],status='BUILD_LIMIT',lb=0.,ub=None)
    if built<seconds:
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options.*')
            res=milp(cost,integrality=ints,bounds=bounds,constraints=constraint,options=dict(
                time_limit=seconds-built,threads=threads,mip_rel_gap=0.,presolve=True))
        if res.status not in (0,1,2):raise ArithmeticError(res.message)
        v=getattr(res,'mip_dual_bound',None)
        rec.update(lb=max(0.,float(v)) if v is not None and np.isfinite(v) else 0.,status=['OPTIMAL','LIMIT','INFEASIBLE'][res.status])
        if res.x is not None:
            rec.update(decode(c,data,res.x))
            assert rec['lb']<=rec['ub']+1e-6 and rec['ub']<=res.fun+1.e-5
            if res.status==0:assert abs(rec['ub']-res.fun)<1e-5
    return dict(rec,elapsed=time.monotonic()-tic)

if __name__=='__main__':
    from test_frontier import brute
    for cap in (0,1):
        for wind in (0,4):
            c=pf.instance(42,10,cap=cap)
            c.update(pts=[[0,0],[4100,-300],[-3100,100],[2000,1100]],n=4,
                     winds=[dict(u=wind,v=-1,p=.35),dict(u=-3,v=2,p=.65)])
            truth=min(score([brute(c['pts'],c['bases'],z,c['kinds'],w) for w in c['winds']],[.35,.65],.9,.5)['value']
                      for z in layouts(c['kinds'],c['capacity']))
            r=solve(c,30);print(cap,wind,r['status'],r['lb'],truth,flush=True)
            assert abs(r['lb']-truth)<1e-6 and abs(r['ub']-truth)<1.e-6
