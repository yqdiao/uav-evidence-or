"""Full shared-arc MILP, two or more distinct bases, one homogeneous aircraft each.
Cold start. O(s n^2) binary edges regardless of candidate base count.
"""
import json,time,math,argparse,warnings,itertools,sys
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import csr_matrix
import campaign,engine,pricing,paper_solver
from check_solution import check
from compile_tasks import local
from pathlib import Path
if sys.platform!="win32":import resource

OUT=Path(__file__).resolve().parent/'extension'
class Matrix:
    def __init__(self):
        self.cols=0;self.rhs=[];self.val=[];self.ix=[];self.len=[];self.spec=[]
    def var(self,shape,c=0,hi=np.inf,bit=False):
        count=int(np.prod(shape))
        a=np.arange(self.cols,self.cols+count,dtype=np.int32).reshape(shape)
        self.spec.append((count,c,1 if bit else hi,int(bit)))
        self.cols+=count
        return a
    def rows(self,lo,hi,*parts):
        # Each part is a vector with one column per row, or (rows,terms).
        n=max(np.shape(i)[0] if np.ndim(i) else 1 for i,x in parts)
        def make(i,x):
            ids=np.broadcast_to(i,(n,))[:,None] if np.ndim(i)<2 else i
            return ids,np.broadcast_to(x if np.ndim(x)!=1 else x[:,None],ids.shape)
        ids,w=zip(*(make(i,x) for i,x in parts))
        a=np.concatenate(ids,axis=1)
        self.ix.append(a.ravel());self.val.append(np.concatenate(w,axis=1).ravel())
        self.len.append(np.full(n,a.shape[1],np.int32))
        self.rhs.append((np.broadcast_to(lo,n),np.broadcast_to(hi,n)))
    def pack(self):
        a=np.concatenate(self.val,dtype=float);b=np.concatenate(self.ix,dtype=np.int32)
        offsets=np.r_[np.int32(0),np.cumsum(np.concatenate(self.len),dtype=np.int32)]
        m=csr_matrix((a,b,offsets),shape=(len(offsets)-1,self.cols))
        self.ix.clear();self.val.clear()
        rhs=[np.concatenate(v) for v in zip(*self.rhs)]
        c,u,bits=[np.concatenate([np.full(row[0],row[k],dtype=np.uint8 if k==3 else float) for row in self.spec]) for k in (1,2,3)]
        return c,bits,Bounds(0,u),LinearConstraint(m,*rhs)

def build(points,winds,lam=.5,alpha=.9,battery=90,bases=None,p=2):
    if bases is None:bases=engine.BASES
    n=len(points);m=len(bases);B=.16*battery
    if len(set(map(tuple,list(points)+list(bases))))!=n+m:raise ValueError('distinct sites required')
    case=paper_solver.instance(points,winds,alpha,lam,battery,p)
    case['bases']=bases;case['types'][0]['count']=p
    paper_solver.validate(case)
    if n<2:raise ValueError('n>=2')
    mdl=Matrix();V=mdl.var;row=mdl.rows;inf=np.inf
    y=V(m,bit=True)
    row(p,p,(y[None,:],1))
    eta=V(1,lam)
    i,j=np.where(~np.eye(n,dtype=bool))
    dest=np.argsort(j,kind='stable')
    meta=[]
    for w in winds:
        t=pricing.physics(points,range(m),w,bases=bases)
        d=t[i,j];H=n*min(B,2*float(t.max()))+1e-7
        out=t[n:,:n].T;back=t[:n,n:]
        L=V(1,w['p']);T=V(1,hi=H);ends=V(m,hi=H)
        if lam:
            ex=V(1,w['p']*lam/(1-alpha))
            row(0,inf,(ex,1),(eta,1),(L,-1))
        a=V(n,hi=H);u=V(n,hi=B);late=V(n,hi=H)
        depart=V(n,hi=B);inward=V(n,hi=B)
        z=V((n,m),bit=True);home=V(n,hi=m-1)
        s=V((n,m),bit=True);f=V((n,m),bit=True)
        x=V(n*(n-1),bit=True);r=V(n,bit=True)
        meta.append((s,f,x,r,t,dict(a=a,u=u,late=late,L=L,T=T,ends=ends,ex=ex if lam else None,
            eta=eta,inward=inward,depart=depart,z=z,home=home)))
        row(1,1,(z,1))
        row(0,0,(home,1),(z,-np.arange(m)[None,:]))
        row(0,0,(depart,1),(z,-out));row(0,0,(inward,1),(z,-back))
        row(0,inf,(u,1),(depart,-1))
        row(-inf,B,(u,1),(inward,1))
        row(0,inf,(a,1),(u,-1))
        row(-2,inf,(late,1),(a,-1))
        row(0,0,(L,1),(T,-.07),(late[None,:],-.07/n),(ends[None,:],-.015))
        row(0,inf,(T,1),(ends,-1))
        row(0,0,(s.T,1),(f.T,-1));row(-inf,0,(s.T,1),(y,-1))
        row(1,1,(s,1),(x[dest].reshape(n,n-1),1))
        row(1,1,(f,1),(x.reshape(n,n-1),1))
        row(-inf,1,(s,1),(r,1))
        for k in range(m):
            row(-inf,0,(s[:,k],1),(z[:,k],-1))
            row(-inf,0,(f[:,k],1),(z[:,k],-1))
            row(-inf,0,(z[:,k],1),(y[k],-1))
            row(-H-B,inf,(ends[k],1),(a,-1),(inward,-1),(z[:,k],-H-B))
        # Home index cannot decrease. Aggregate end labels equal start labels,
        # hence each used edge has identical home at both ends.
        row(1-m,inf,(home[j],1),(home[i],-1),(x,1-m))
        row(-H,inf,(a[j],1),(a[i],-1),(x,-H-d))
        row(-B,inf,(u[j],1),(u[i],-1),(x,-B-d),(r[j],B+d))
        M=H+2*B
        row(-2*M,inf,(a[j],1),(a[i],-1),(inward[i],-1),(depart[j],-1),(x,-M),(r[j],-M))
    return mdl.pack(),(case,y,i,j,meta)

def decode(data,solution):
    case,y,i,j,meta=data
    z=np.where(solution[y]>.5)[0].tolist()
    plans=[]
    for s,f,x,r,t,_ in meta:
        seqs=[];arr=[None]*len(case['targets']);n=len(arr);ends=[]
        mask=solution[x]>.5
        succ=dict(zip(i[mask].tolist(),j[mask].tolist()))
        for k,h in enumerate(z):
            starts=np.flatnonzero(solution[s[:,h]]>.5)
            if len(starts)==0:continue
            if len(starts)!=1:raise ArithmeticError('starts')
            prev=n+h;at=int(starts[0]);tm=start=slot=0;seq=[]
            while True:
                if arr[at] is not None:raise ArithmeticError('repeated visit')
                tm+=float(t[prev,at]);arr[at]=tm;seq.append(at)
                nxt=succ.pop(at,None)
                if nxt is None or solution[r[nxt]]>.5:
                    tm+=float(t[at,n+h])
                    seqs.append(dict(drone=k,slot=slot,home=h,targets=seq,start_min=start,finish_min=tm))
                    slot+=1;seq=[];start=tm;prev=n+h
                else:prev=at
                if nxt is None:
                    if solution[f[at,h]]<.5:raise ArithmeticError('wrong end')
                    break
                at=nxt
            ends.append(tm)
        if succ or None in arr:raise ArithmeticError('incomplete chain')
        late=[max(0,a-2) for a in arr]
        plans.append(dict(routes=seqs,completion_min=arr,tardiness_min=late,finish_min=max(ends),
            loss=.07*(max(ends)+sum(late)/n)+.015*sum(ends)))
    obj=engine.risk(plans,[dict(p=w['prob']) for w in case['winds']],case['alpha'],case['risk_weight'])
    check(case,dict(home=z,selected_bases=z,scenarios=plans,objective=obj['value']),tol=1e-7)
    return dict(z=z,plans=plans,**obj)

def solve(points,winds,limit=60,**kw):
    tic=time.perf_counter()
    (c,bits,bounds,con),data=build(points,winds,**kw)
    build_s=time.perf_counter()-tic
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
        res=milp(c,integrality=bits,bounds=bounds,constraints=con,
            options=dict(time_limit=max(.01,limit-build_s),threads=1,mip_rel_gap=0.,presolve=True))
    wall=time.perf_counter()-tic
    ans=decode(data,res.x) if res.x is not None else None
    lb=getattr(res,'mip_dual_bound',None)
    if lb is not None and not math.isfinite(lb):lb=None
    if res.status not in (0,1,2):raise ArithmeticError(res.message)
    if res.status==0 and (not ans or abs(ans['value']-res.fun)>2e-6):raise ArithmeticError('objective')
    return dict(n=len(points),scenarios=len(winds),variables=len(c),binary=int(bits.sum()),rows=con.A.shape[0],
       nonzeros=con.A.nnz,build_s=build_s,wall_s=wall,limit=limit,status=['OPTIMAL_TOL','LIMIT','INFEASIBLE'][res.status],
       lb=lb,ub=ans and ans['value'],nodes=getattr(res,'mip_node_count',None),solution=ans,
       peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if sys.platform!='win32' else None)
def test():
    from random import Random
    rng=Random(321);counts=[0,0,0]
    for k in range(40):
        n=2+k%3;pts=[[rng.randrange(1,3000),rng.randrange(1,3200)] for _ in range(n)]
        winds=[dict(u=7,v=0,p=.2),dict(u=-2,v=-5,p=.8)]
        lam=rng.choice([0,.5]);bat=rng.choice([16,22,27,38,90])
        vals=[]
        for z in itertools.combinations(range(3),2):
            plans=[engine.recourse(z,pts,w,bat) for w in winds]
            if all(plans):vals.append(engine.risk(plans,winds,.9,lam)['value'])
        result=solve(pts,winds,limit=15,lam=lam,battery=bat)
        if vals:
            assert result['status']=='OPTIMAL_TOL' and abs(result['ub']-min(vals))<2e-6,(k,result['status'],result['ub'],min(vals))
            counts[0]+=1
            counts[2]+=int(any(any(r['slot']>0 for r in s['routes']) for s in result['solution']['plans']))
        else:
            assert result['status']=='INFEASIBLE';counts[1]+=1
    print('Full sparse formulation PASS feasible/infeasible/with battery reset',counts,flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--test',action='store_true')
    ap.add_argument('--n',type=int,choices=campaign.SIZES)
    ap.add_argument('--seed',type=int,default=42)
    ap.add_argument('--out',type=Path,default=OUT/'cold')
    ap.add_argument('--limit',type=int,default=60)
    args=ap.parse_args()
    if args.test:test()
    else:
        src=campaign.OUT/'training.json'
        d=json.loads(src.read_bytes())
        c=next(v for v in d['cases'] if v['n']==args.n and v['seed']==args.seed)
        p=[local(g) for g in c['nodes']]
        res=solve(p,d['winds'],limit=args.limit)
        ref=c['policies'][1]
        if res['status']=='INFEASIBLE' or (res['lb'] is not None and res['lb']>ref['ub']+1e-6):raise ArithmeticError('contradiction')
        res.update(seed=args.seed,sha256=engine.digest(src.read_bytes()),instance=paper_solver.canonical_hash(paper_solver.instance(p,d['winds'],.9,.5,90,2)))
        args.out.mkdir(exist_ok=True,parents=True)
        campaign.write(args.out/f"n{args.n}_s{args.seed}.json",res)
        print({k:v for k,v in res.items() if k!='solution'},flush=True)
