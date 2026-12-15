"""Two homogeneous drones. Duty columns include every flight and all arrivals.
Exact DFS pricing on small instances, bounded search otherwise. A restricted
master value is NEVER used to prune a node with unfinished pricing.
"""
import itertools, math, warnings, time
from collections import namedtuple
import numpy as np
from scipy.optimize import linprog, linear_sum_assignment
from scipy.sparse.csgraph import minimum_spanning_tree
from engine import BASES
from forest import forest
from paper_solver import instance, unpack, validate, validate_first_stage

Duty=namedtuple('Duty','k seq mask duration fee')
EPS=1e-8

def physics(points,homes,w,bases=BASES):
    pos=np.array(list(points)+[bases[j] for j in homes],float)
    delta=pos[None,:,:]-pos[:,None,:]
    dsq=(delta**2).sum(axis=2)
    wind=np.array([w['u'],w['v']],float)
    if not np.isfinite(pos).all() or not np.isfinite(wind).all() or wind@wind>100+1e-9:
        raise ValueError('outside calibrated wind domain')
    dot=delta@wind
    k=225-wind@wind
    return (np.sqrt(dot*dot+k*dsq)-dot)/(60*k)

def structural(t,reachable):
    """Contract both depots. First arrivals, metric forest and cycle cover."""
    n=len(t)-2
    # Shortcut intermediate returns, retaining one (possibly empty) tour per drone.
    C=t.copy()
    np.fill_diagonal(C[:n,:n],np.inf)
    r,j=linear_sum_assignment(C)
    assignment=float(C[r,j].sum())
    # Closed paths telescope under the wind potential. Symmetric MST is valid.
    G=(t+t.T)/2
    # One super-root, using the cheaper edge from either home. A zero edge
    # is absent in scipy graphs, so omit the MST bound for coincident sites.
    tree=G[:-1,:-1].copy()
    tree[n,:n]=tree[:n,n]=G[n:,:n].min(axis=0)
    mst=0. if np.any(tree[np.triu_indices(n+1,1)]<=1e-8) else float(minimum_spanning_tree(tree).sum())
    direct=np.where(reachable,t[n:,:n],np.inf).min(axis=0)
    radial=np.where(reachable,t[:n,n:].T+t[n:,:n],np.inf).min(axis=0)
    total=max(mst,assignment,radial.max(),forest(t))
    incoming=np.sort(C[:,:n].min(axis=0))
    prefix=np.cumsum(incoming)/2
    # By the k-th arrival the two aircraft have spent at least the sum of
    # the k cheapest possible incoming times. Combine with direct arrivals.
    arrival=np.maximum(np.sort(direct),prefix)
    end=max(total/2,radial.max())
    return float(.07*(end+np.maximum(0,arrival-2).mean())+.015*total)

class Search:
    def __init__(self,points,z,w,battery):
        self.n=n=len(points)
        if not n or len(z)!=2 or any(j not in range(3) for j in z) or not 0<battery<=500:raise ValueError('invalid instance')
        self.t=physics(points,z,w)
        self.d=self.t.tolist()
        self.max_time=battery*.8/5
        self.ok=self.t[n:,:n]+self.t[:n,n:].T<=self.max_time+1e-9
        self.W=.07/n
        self.full=(1<<n)-1
        self.pool=[{},{}]
        self.inc=math.inf
        self.best=None
        self.points,self.z,self.w,self.battery=points,z,w,battery
        self.stats=dict(nodes=0,branches=0,lp=0,added=0,labels=0,closed_lp=0,pruned=0,open=0)
        self.log=[]
        self.stats['complements']=0

    def make(self,k,order):
        # Greedy flight breaks for a seed. Pricing also considers early returns.
        base=self.n+k
        prev=base
        d=self.d
        tm=start=late=mask=0
        seq=[]
        for i in order:
            if tm-start+d[prev][i]+d[i][base]>self.max_time+1e-9:
                tm+=d[prev][base]
                prev=base
                start=tm
                seq.append(-1)
            tm+=d[prev][i]
            late+=max(0.,tm-2)
            mask|=1<<i
            seq.append(i)
            prev=i
        tm+=d[prev][base]
        return Duty(k,tuple(seq),mask,tm,.015*tm+self.W*late)

    def add(self,col):
        pool=self.pool[col.k]
        if col.seq in pool:return False
        pool[col.seq]=col
        return True

    def update(self,a,b):
        if a.mask^b.mask!=self.full or a.k!=0 or b.k!=1:raise AssertionError('bad cover')
        val=a.fee+b.fee+.07*max(a.duration,b.duration)
        if val<self.inc:
            self.inc=val
            self.best=(a,b)

    def pair(self):
        # Exact integer restricted master by complementary masks for two drones.
        index={}
        for a in self.pool[0].values():index.setdefault(a.mask,[]).append(a)
        for b in self.pool[1].values():
            for a in index.get(self.full^b.mask,()):self.update(a,b)

    def nearest(self,k,ix):
        d=self.d
        seq=[];left=set(ix);prev=base=self.n+k;used=0
        while left:
            i=min(left,key=lambda i:(d[prev][i],i))
            if used+d[prev][i]+d[i][base]>self.max_time+1.e-9:
                prev=base;used=0
                i=min(left,key=lambda i:(d[prev][i],i))
            seq.append(i);left.remove(i)
            used+=d[prev][i];prev=i
        return self.make(k,seq)

    def seed(self,fixed,root):
        n=self.n
        for k in (0,1):
            if root:self.add(self.make(k,[]))
        free=[i for i in range(n) if i not in fixed]
        must=[[i for i in fixed if fixed[i]==k] for k in (0,1)]
        delta=self.t[n,:n]+self.t[:n,n]-self.t[n+1,:n]-self.t[:n,n+1]
        m=len(free)
        orders=[sorted(free,key=lambda i:delta[i])]
        if root:
            orders.extend(sorted(free,key=lambda i:self.points[i][axis]) for axis in (0,1))
        for order in orders:
            cuts={m//2,sum(delta[i]<0 for i in order)}
            if root:cuts.update(round(m*i/6) for i in range(7))
            for cut in sorted(cuts):
                a=self.nearest(0,must[0]+order[:cut])
                b=self.nearest(1,must[1]+order[cut:])
                self.add(a);self.add(b);self.update(a,b)

    def improve(self,rounds=2):
        # Move one boundary task, or reverse a contiguous subsequence.
        for _ in range(rounds):
            old=self.inc
            a,b=self.best
            for k,duty in enumerate((a,b)):
                v=[i for i in duty.seq if i>=0]
                other=[i for i in (b,a)[k].seq if i>=0]
                for i,x in enumerate(v):
                    for j in range(i+2,min(i+9,len(v)+1)):
                        u=self.make(k,v[:i]+v[i:j][::-1]+v[j:])
                        if u.duration<duty.duration-1e-8 or u.fee<duty.fee-1e-8:
                            self.update(u,b) if k==0 else self.update(a,u)
                    if not self.ok[1-k,x]:continue
                    u=self.make(k,v[:i]+v[i+1:])
                    h=self.n+1-k
                    j=min(range(len(other)+1),key=lambda j:self.d[other[j-1] if j else h][x]+self.d[x][other[j] if j<len(other) else h]-self.d[other[j-1] if j else h][other[j] if j<len(other) else h])
                    z=self.make(1-k,other[:j]+[x]+other[j:])
                    self.update(u,z) if k==0 else self.update(z,u)
            self.add(self.best[0]);self.add(self.best[1])
            if self.inc>=old-EPS:break

    def master(self,fixed):
        need=[sum(1<<i for i,a in fixed.items() if a==k) for k in (0,1)]
        cols=[q for k in (0,1) for q in self.pool[k].values()
              if q.mask&need[k]==need[k] and not q.mask&need[1-k]]
        n=self.n;m=len(cols)
        A=np.zeros((n+2,m+1));G=np.zeros((2,m+1));G[:,-1]=-1
        for j,q in enumerate(cols):
            A[[i for i in q.seq if i>=0],j]=1
            A[n+q.k,j]=1
            G[q.k,j]=q.duration
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
            lp=linprog([q.fee for q in cols]+[.07],G,[0.,0.],A,np.ones(n+2),
                method='highs-ds',options=dict(threads=1,dual_feasibility_tolerance=1.e-9,primal_feasibility_tolerance=1.e-9))
        self.stats['lp']+=1
        if not lp.success:raise ArithmeticError(lp.message)
        return lp,cols

    def price(self,k,fixed,lp,exact):
        n=self.n;h=n+k
        dual=lp.eqlin.marginals.tolist()
        mult=.015-lp.ineqlin.marginals[k]
        d=self.d;W=self.W
        allowed=[i for i in range(n) if fixed.get(i,k)==k]
        required=sum(1<<i for i,v in fixed.items() if v==k)
        scores={}
        def emit(seq,mask,t,late,gain,last):
            if mask&required!=required or seq in self.pool[k]:return
            end=t+d[last][h]
            rc=mult*end+W*late-gain-dual[h]
            if rc < -1e-8:scores[seq]=(rc,Duty(k,seq,mask,end,.015*end+W*late))
        if exact:
            def dfs(seq,mask,t,used,late,gain,last):
                self.stats['labels']+=1
                emit(seq,mask,t,late,gain,last)
                # Triangle inequality: extensions cannot finish earlier than direct return.
                lb=mult*(t+d[last][h])+W*late-gain-dual[h]
                lb+=sum(min(0.,W*max(0.,t+d[last][i]-2)-dual[i]) for i in allowed if not mask>>i&1)
                if lb>=-EPS:return
                for i in allowed:
                    if mask>>i&1:continue
                    for restart in range(1+int(last!=h)):
                        dt=d[h if restart else last][i]
                        u=dt if restart else used+dt
                        if u+d[i][h]>self.max_time+1e-9:continue
                        arrival=t+dt+(d[last][h] if restart else 0.)
                        dfs(seq+((-1,i) if restart else (i,)),mask|1<<i,arrival,u,late+max(0.,arrival-2),gain+dual[i],i)
            dfs((),0,0.,0.,0.,0.,h)
        else:
            # Several dual-guided elementary paths; price each prefix, including restarts.
            for weight in (.15,.65,1.6):
                seq=();mask=0;prev=h;t=used=late=gain=0.
                left=set(allowed)
                while left:
                    def score(i):
                        a=d[prev][i];b=d[i][h]
                        dt=a if used+a+b<=self.max_time+1e-9 else d[prev][h]+d[h][i]
                        return (0 if i in fixed else 1, weight*mult*dt+W*max(0,t+dt-2)-dual[i],i)
                    i=min(left,key=score)
                    left.remove(i)
                    if used+d[prev][i]+d[i][h]>self.max_time+1e-9:
                        t+=d[prev][h];prev=h;used=0;seq+=(-1,)
                    dt=d[prev][i];used+=dt;t+=dt;prev=i
                    mask|=1<<i;seq+=(i,);gain+=dual[i];late+=max(0.,t-2)
                    emit(seq,mask,t,late,gain,prev)
                    self.stats['labels']+=1
        return sorted(scores.values())[:12 if exact else 4]

    def decode(self):
        arrivals=[None]*self.n;routes=[]
        for k,col in enumerate(self.best):
            if not col.seq:continue
            prev=home=self.n+k
            tm=start=slot=0;targets=[]
            for i in col.seq+(-1,):
                if i==-1:
                    tm+=self.d[prev][home]
                    routes.append(dict(drone=k,slot=slot,home=self.z[k],targets=targets,start_min=start,finish_min=tm))
                    targets=[];prev=home;start=tm;slot+=1
                else:
                    targets.append(i)
                    tm+=self.d[prev][i]
                    arrivals[i]=tm;prev=i
        sol=dict(routes=routes,completion_min=arrivals,tardiness_min=[max(0,t-2) for t in arrivals],
                 finish_min=max(d.duration for d in self.best),loss=self.inc)
        c=instance(self.points,[dict(self.w,p=1.)],.9,0,self.battery,len(set(self.z)))
        validate(c)
        z=validate_first_stage(c,[int(j==a) for j in range(3) for a in self.z])
        return unpack(c,c['winds'][0],z,sol)

    def solve(self,nodes=3,iterations=5,exact_max=5,retain=True,strength=0):
        start=time.perf_counter()
        if not self.ok.any(axis=0).all():
            return dict(status='INFEASIBLE',unreachable=np.flatnonzero(~self.ok.any(axis=0)).tolist())
        lower=structural(self.t,self.ok)
        fixed={i:int(not self.ok[0,i]) for i in range(self.n) if not self.ok[:,i].all()}
        self.seed(fixed,True)
        self.improve()
        if retain:self.improve()
        original=self.inc
        if strength:
            from strong import certified,walk
            tree=certified(self.t,2,iterations=min(strength,75))
            dual=walk(self.t,2,original,strength,self.max_time)
            if strength>120:dual=max(dual,walk(self.t,2,original,120,self.max_time))
            lower=max(lower,tree,dual)
            if lower>original+1.e-7:raise ArithmeticError('new bound exceeds feasible')
            self.stats.update(forest_wins=int(lower==tree),walk_wins=int(lower==dual))
        queue=[(fixed,lower)]
        exact=self.n<=min(6,exact_max)
        bounds=[]
        while queue and self.stats['nodes']<nodes:
            fixes,bound=queue.pop(0)
            if bound>=self.inc-1.e-7:
                self.stats['pruned']+=1;bounds.append(bound);continue
            self.stats['nodes']+=1
            if self.stats['nodes']>1:self.seed(fixes,False)
            entry=dict(fixed=sorted(fixes.items()),iterations=[],closed=False)
            self.log.append(entry)
            for it in range(iterations):
                lp,cols=self.master(fixes)
                added=0
                for k in (0,1):
                    for rank,(rc,col) in enumerate(self.price(k,fixes,lp,exact)):
                        if self.add(col):added+=1
                        # Round the most negative column to a feasible duty pair.
                        if rank==0 and not exact and all(self.ok[1-k,i] for i in range(self.n) if not col.mask>>i&1):
                            comp=self.nearest(1-k,[i for i in range(self.n) if not col.mask>>i&1])
                            if self.add(comp):self.stats['complements']+=1
                entry['iterations'].append([float(lp.fun),added])
                self.stats['added']+=added
                self.pair()
                if not added:
                    if exact:
                        entry['closed']=True
                        self.stats['closed_lp']+=1
                        bound=max(bound,float(lp.fun)-1.e-7)
                    break
            if added:lp,cols=self.master(fixes)
            if bound>self.inc+1.e-6 and not fixes:raise ArithmeticError('invalid root certificate')
            if bound>=self.inc-2.e-7:
                self.stats['pruned']+=1;bounds.append(bound);continue
            alloc=[0.]*self.n
            for x,q in zip(lp.x,cols):
                if q.k==0 and x>1e-9:
                    for i in q.seq:
                        if i>=0:alloc[i]+=float(x)
            free=[i for i in range(self.n) if i not in fixes]
            if not free:
                bounds.append(bound);self.stats['open']+=1
                continue
            i=min(free,key=lambda i:(abs(alloc[i]-.5),abs(self.d[self.n][i]-self.d[self.n+1][i])))
            entry.update(branch=i,fraction=alloc[i])
            self.stats['branches']+=1
            for k in (0,1):queue.append(({**fixes,i:k},bound))
        self.stats['open']+=len(queue)
        bounds.extend(b for _,b in queue)
        lb=min([self.inc]+bounds)
        if nodes or not retain:self.improve()
        if lb>self.inc+1e-6:raise ArithmeticError('invalid lower bound')
        lb=min(lb,self.inc)
        plan=self.decode()
        return dict(status='OPTIMAL_TOL' if self.inc-lb<=1e-6 else 'FEASIBLE_LIMIT',lb=lb,ub=self.inc,
             seed_loss=original,plan=plan,stats=dict(self.stats,columns=sum(map(len,self.pool))),trace=self.log,
             seconds=time.perf_counter()-start)

def solve(payload):
    points,z,w,battery,options=payload
    return Search(points,z,w,battery).solve(**options)
