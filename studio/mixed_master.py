"""Finite deployment master with explicit risk variables and optional MILP cross-check."""
import itertools, math
import numpy as np
import paper_solver
from p0_benders import LinearModel,solve_highs
from check_solution import tail_cvar

def layouts(kinds,capacity):
    if not kinds or not capacity or any(type(c)!=int or c<0 for c in capacity):
        raise ValueError('fleet or capacity')
    def visit(z):
        k=len(z)
        if k==len(kinds):
            yield tuple(z)
            return
        for j,c in enumerate(capacity):
            if z.count(j)>=c or any(z[l]>j for l in range(k) if kinds[l]==kinds[k]):continue
            yield from visit(z+[j])
    return list(visit([]))

def score(loss,p,alpha,lam,radius=0.):
    # TV <= radius: move the lowest available mass to a largest loss.
    # Equivalently, replace the bottom radius of the nominal upper tail by max.
    if not (0<alpha<1 and 0<=radius<=1 and lam>=0 and len(loss)==len(p)
            and min(p)>0 and abs(sum(p)-1)<1e-9):raise ValueError('risk inputs')
    mu=float(np.dot(loss,p))
    nominal=float(tail_cvar(loss,p,alpha))
    tau=1-alpha
    shift=min(tau,radius)
    robust=nominal
    if shift:
        robust=(max(loss)*shift+(tau-shift)*tail_cvar(loss,p,alpha+shift))/tau if tau-shift>1e-12 else max(loss)
    return dict(mean=mu,cvar=nominal,worst=float(robust),value=float(mu+lam*robust))

class Master:
    """Point cuts and globally valid aircraft/home cuts. No route variables."""
    def __init__(self,kinds,capacity,p,alpha=.9,lam=.5,radius=0.):
        self.homes=layouts(kinds,capacity)
        self.kinds=kinds
        self.capacity=capacity
        self.p=p
        self.risk=(alpha,lam,radius)
        self.theta=np.zeros((len(self.homes),len(p)))
        self.excluded=set()
        self.visited=set()
        self.upper={}
        self.indices=np.asarray(self.homes,dtype=int)
        score([0.]*len(p),p,*self.risk)

    def apply(self,i,rows):
        if i in self.visited or len(rows)!=len(self.p):raise ValueError('repeated or partial batch')
        self.visited.add(i)
        if any(r['status']=='INFEASIBLE' for r in rows):
            self.excluded.add(i)
            return
        for o,r in enumerate(rows):
            if r['lb']>r['ub']+1e-7 or not math.isfinite(r['lb']+r['ub']):raise ArithmeticError('invalid recourse')
            self.theta[i,o]=max(self.theta[i,o],r['lb']-1e-9)
            a=r.get('affine')
            if a:
                v=np.asarray(a['coef'])[np.arange(len(self.kinds)),self.indices].sum(axis=1)+a['constant']
                self.theta[:,o]=np.maximum(self.theta[:,o],v)
        self.upper[i]=[r['ub'] for r in rows]
        for j,u in self.upper.items():
            if np.any(self.theta[j]>np.asarray(u)+1e-7):raise ArithmeticError('crossed scenario cuts')

    def refine(self,i,rows):
        if i not in self.upper or [r['o'] for r in rows]!=list(range(len(self.p))):
            raise ValueError('missing incumbent or incomplete reprice')
        for o,r in enumerate(rows):
            if not math.isfinite(r['lb']+r['ub']):raise ValueError('nonfinite')
            self.theta[i,o]=max(self.theta[i,o],r['lb']-1.e-9)
            self.upper[i][o]=min(self.upper[i][o],r['ub'])
            if 'affine' in r:
                a=r['affine']
                values=np.asarray(a['coef'])[np.arange(len(self.kinds)),self.indices].sum(axis=1)+a['constant']
                self.theta[:,o]=np.maximum(self.theta[:,o],values)
        if any(np.any(self.theta[j]>np.asarray(y)+1e-7) for j,y in self.upper.items()):
            raise ArithmeticError('invalid tightened cut')

    def optimize(self):
        # Partial minimization over theta, eta, excess. Keep visited bounds in the
        # global minimum even if the next subproblem is selected from unseen homes.
        options=[(score(v,self.p,*self.risk)['value'],i) for i,v in enumerate(self.theta) if i not in self.excluded]
        if not options:return None
        lb,i=min(options)
        todo=min((q for q in options if q[1] not in self.visited),default=(None,None))
        ub,j=min(((score(v,self.p,*self.risk)['value'],k) for k,v in self.upper.items()),default=(None,None))
        if ub is not None and lb>ub+1e-7:raise ArithmeticError('master bound')
        return dict(lb=lb,ub=ub,best=j,master=i,next=todo[1],unseen_bound=todo[0])

    def milp(self):
        # One binary per capacity-feasible deployment. Link every individual
        # home and opening explicitly. Disaggregate theta by deployment.
        model=LinearModel()
        ids=[i for i in range(len(self.homes)) if i not in self.excluded]
        if not ids:return dict(status='INFEASIBLE')
        x={i:model.var(f'x{i}',ub=1,integer=True) for i in ids}
        model.row('choose',[(v,1) for v in x.values()],1,1)
        for j,c in enumerate(self.capacity):
            y=model.var(f'y{j}',ub=1,integer=True)
            z=[model.var(f'z{j}_{k}',ub=1,integer=True) for k in range(len(self.kinds))]
            for k,v in enumerate(z):
                model.row(f'home{j}_{k}',[(v,1)]+[(x[i],-1) for i in ids if self.homes[i][k]==j],0,0)
            model.row(f'capacity{j}',[(v,1) for v in z]+[(y,-c)],ub=0)
            model.row(f'open{j}',[(v,1) for v in z]+[(y,-1)],lb=0)
        alpha,lam,radius=self.risk
        tau=1-alpha;shift=min(tau,radius)
        eta=model.var('eta',cost=lam*(tau-shift)/tau)
        peak=model.var('peak',cost=lam*shift/tau)
        for o,p in enumerate(self.p):
            t=model.var(f'theta{o}',lb=0,cost=p)
            model.row(f'cuts{o}',[(t,1)]+[(x[i],-self.theta[i,o]) for i in ids],lb=0)
            model.row(f'peak{o}',[(peak,1),(t,-1)],lb=0)
            if shift<tau:
                excess=model.var(f'excess{o}',cost=lam*p/tau)
                model.row(f'tail{o}',[(excess,1),(eta,1),(t,-1)],lb=0)
        r=solve_highs(model,False,30)
        if r['status']!='OPTIMAL':raise ArithmeticError(r['status'])
        i=max(ids,key=lambda j:r['x'][x[j]])
        answer=self.optimize()
        if abs(r['objective']-answer['lb'])>1e-6 or abs(score(self.theta[i],self.p,*self.risk)['value']-answer['lb'])>1e-6:
            raise ArithmeticError('master formulations disagree')
        return dict(status=r['status'],index=i,value=r['objective'],bound=r['best_bound'])
