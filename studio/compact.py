"""Complete arc MILP, equivalent for p=2, two homogeneous aircraft and zero handling.
One nonempty or idle chain per selected base. The reset arc i -> home -> j
spends a fresh battery after home, without resetting the global clock.
"""
import itertools, math, time, warnings
from engine import BASES, risk
from paper_solver import instance, validate, validate_first_stage, unpack
from pricing import physics
from model import LinearModel, solve_highs

def build(points,winds,lam=.5,alpha=.9,battery=90):
    c=instance(points,winds,alpha,lam,battery,2)
    validate(c)
    n=len(points)
    if len(set(map(tuple,points+BASES)))!=n+3:raise ValueError('requires distinct locations')
    I=range(n);J=range(3)
    mdl=LinearModel()
    def var(cost=0.,ub=math.inf):return mdl.var(str(len(mdl.cost)),ub=ub,cost=cost)
    def binary():return mdl.var(str(len(mdl.cost)),ub=1,integer=1)
    y=[binary() for j in J]
    mdl.row([(v,1) for v in y],2,2)
    eta=var(lam)
    meta=[]
    B=.8*battery/5
    for w in winds:
        t=physics(points,list(J),w)
        H=n*min(B,2*float(t.max()))
        end=var(ub=H)
        objective=var(w['p'])
        if lam:
            xi=var(w['p']*lam/(1-alpha))
            mdl.row([(xi,1),(eta,1),(objective,-1)],lb=0)
        arr=[var(ub=H) for i in I]
        used=[var(ub=B) for i in I]
        late=[var(ub=H) for i in I]
        coverage=[[] for i in I]
        cost=[(objective,1),(end,-.07)]+[(v,-.07/n) for v in late]
        for i in I:mdl.row([(late[i],1),(arr[i],-1)],lb=-2)
        arcs={}
        for j in J:
            h=n+j
            valid=[i for i in I if t[i,h]+t[h,i]<=B+1e-9]
            starts=[];ends=[];flow=[[] for i in I];elapsed=[(end,1)]
            def arc(i,l,reset,d):
                x=binary()
                arcs[j,i,l,reset]=x
                cost.append((x,-.015*d));elapsed.append((x,-d))
                if i<0:starts.append((x,1))
                else:flow[i].append((x,-1))
                if l<0:ends.append((x,1))
                else:
                    flow[l].append((x,1))
                    coverage[l].append((x,1))
                    if i<0:
                        mdl.row([(arr[l],1),(x,-d)],lb=0)
                    else:
                        mdl.row([(arr[l],1),(arr[i],-1),(x,-H-d)],lb=-H)
                    if reset or i<0:
                        mdl.row([(used[l],1),(x,-t[h,l])],lb=0)
                    else:
                        mdl.row([(used[l],1),(used[i],-1),(x,-B-d)],lb=-B)
                return x
            for i in valid:
                arc(-1,i,False,t[h,i]);arc(i,-1,False,t[i,h])
                for l in valid:
                    if i==l:continue
                    if t[h,i]+t[i,l]+t[l,h]<=B+1e-9:arc(i,l,False,t[i,l])
                    arc(i,l,True,t[i,h]+t[h,l])
            mdl.row(starts+[(y[j],-1)],ub=0)
            mdl.row(starts+[(v,-1) for v,_ in ends],0,0)
            mdl.row(elapsed,lb=0)
            for i in valid:
                mdl.row(flow[i],0,0)
                incoming=[v for v,s in flow[i] if s==1]
                mdl.row([(v,1) for v in incoming]+[(y[j],-1)],ub=0)
                mdl.row([(used[i],1)]+[(v,t[i,h]) for v in incoming],ub=B)
                mdl.row([(arr[i],1)]+[(v,-t[h,i]) for v in incoming],lb=0)
                mdl.row([(end,1),(arr[i],-1)]+[(v,-t[i,h]) for v in incoming],lb=0)
        for row in coverage:mdl.row(row,1,1)
        mdl.row(cost,0,0)
        meta.append((arcs,t))
    return mdl,(y,c,meta)

def decode(details,x):
    y,c,meta=details
    z=[j for j,v in enumerate(y) if x[v]>.5]
    zz=validate_first_stage(c,[int(a==j) for j in range(3) for a in z])
    n=len(c['targets'])
    plans=[]
    for w,(arcs,t) in zip(c['winds'],meta):
        arr=[None]*n;routes=[];fin=[]
        for k,j in enumerate(z):
            succ={i:(l,r) for (a,i,l,r),ix in arcs.items() if j==a and x[ix]>.5}
            if not succ:continue
            start=tm=slot=0
            i=-1;seq=[];h=n+j
            while True:
                l,reset=succ.pop(i)
                if l==-1 or reset:
                    tm+=t[i,h]
                    routes.append(dict(drone=k,slot=slot,home=j,targets=seq,start_min=start,finish_min=tm))
                    slot+=1;seq=[];start=tm
                    if l==-1:break
                tm+=t[h if i==-1 or reset else i,l]
                arr[l]=tm;seq.append(l);i=l
            if succ:raise ValueError('disconnected cycle')
            fin.append(tm)
        late=[max(0,a-2) for a in arr]
        loss=.07*(max(fin)+sum(late)/n)+.015*sum(fin)
        plans.append(unpack(c,w,zz,dict(routes=routes,completion_min=arr,tardiness_min=late,finish_min=max(fin),loss=loss)))
    return dict(z=z,plans=plans,**risk(plans,[dict(p=w['prob']) for w in c['winds']],c['alpha'],c['risk_weight']))

def solve(points,winds,seconds=25,**opts):
    start=time.perf_counter()
    m,meta=build(points,winds,**opts)
    built=time.perf_counter()-start
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
        r=solve_highs(m,max(.01,seconds-built))
    elapsed=time.perf_counter()-start
    best=decode(meta,r['x']) if r['x'] is not None else None
    if r['optimal'] and abs(best['value']-r['objective'])>1.e-6:raise ArithmeticError('objective mismatch')
    if best and r['bound'] is not None and best['value']<r['bound']-1.e-6:raise ArithmeticError('bound conflict')
    return dict(status='OPTIMAL_TOL' if r['optimal'] else 'INFEASIBLE' if r['infeasible'] else 'LIMIT' if r['status']==1 else 'ERROR',
        lb=r['bound'] if r['bound'] is not None and math.isfinite(r['bound']) else None,ub=best['value'] if best else None,
        seconds=elapsed,build_s=built,variables=len(m.cost),constraints=len(m.rows),best=best)

if __name__=='__main__':
    import benchmark
    for c in benchmark.cases():
        w=[dict(u=v['east_ms'],v=v['north_ms'],p=v['prob']) for v in c['winds']]
        if c['p']!=2:continue
        opt=benchmark.oracle(c)[1]
        r=solve(c['targets'],w,lam=c['risk_weight'])
        print(len(c['targets']),len(w),opt,r['lb'],r['ub'],r['seconds'],flush=True)
        assert r['lb']<=opt+1.e-6 and opt<=r['ub']+1.e-6
