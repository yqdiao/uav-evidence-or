"""Local LP/MILP oracle for structural lower bounds over deployment neighborhoods."""
from __future__ import annotations

import math
import time

from p0_benders import LinearModel, drone_kinds, normalize_z, solve_copt, solve_highs
from structural_cuts import scarcity_weights, singleton


def build_oracle(c,wind,zbar,radius,relax=True,weights=None):
    zbar=normalize_z(c,zbar);hs=drone_kinds(c);b=len(c["bases"]);n=len(c["targets"])
    weights=weights or {k:1 for k in range(len(hs))};mdl=LinearModel()
    y=[mdl.var(f"y_{j}",ub=1,integer=not relax) for j in range(b)]
    z={(j,k):mdl.var(f"z_{j}_{k}",ub=1,integer=not relax) for j in range(b) for k in range(len(hs))}
    mdl.row("open_exactly_p",[(v,1) for v in y],c["p"],c["p"])
    for k in range(len(hs)):mdl.row(f"one_home_{k}",[(z[j,k],1) for j in range(b)],1,1)
    for j in range(b):
        for h,t in enumerate(c["types"]):
            terms=[(z[j,k],1) for k in range(len(hs)) if hs[k]==h]
            mdl.row(f"present_{j}_{h}",terms+[(y[j],-1)],lb=0)
            mdl.row(f"closed_{j}_{h}",terms+[(y[j],-t["count"])],ub=0)
    # 0.5 weighted Hamming distance equals weighted drone relocations.
    ones=sum(weights[k] for (j,k),v in zbar.items() if v)
    dist_terms=[]
    for key,v in zbar.items():dist_terms.append((z[key],-.5*weights[key[1]] if v else .5*weights[key[1]]))
    mdl.row("neighborhood",dist_terms,ub=radius-.5*ones)
    T=mdl.var("T_lb",cost=c["theta"]/c["t_ref"])
    ptotal=sum(c["priority"]);pairs=[]
    for i in range(n):
        cand=[]
        for j in range(b):
            for k,h in enumerate(hs):
                q=singleton(c,wind,j,h,i)
                if q is not None:cand.append((j,k,q))
        if not cand:
            # An empty selector row makes the oracle correctly infeasible.
            mdl.row(f"empty_completion_{i}",[],1,1);continue
        ac=[];ad=[]
        for j,k,q in cand:
            a=mdl.var(f"a_{i}_{j}_{k}",ub=1,integer=not relax)
            d=mdl.var(f"d_{i}_{j}_{k}",ub=1,integer=not relax)
            ac.append((a,1));ad.append((d,1))
            mdl.row(f"link_a_{i}_{j}_{k}",[(a,1),(z[j,k],-1)],ub=0)
            mdl.row(f"link_d_{i}_{j}_{k}",[(d,1),(z[j,k],-1)],ub=0)
            pairs.append((i,j,k,q,a,d))
        mdl.row(f"choose_completion_{i}",ac,1,1);mdl.row(f"choose_duration_{i}",ad,1,1)
        C=mdl.var(f"C_lb_{i}")
        L=mdl.var(f"L_lb_{i}",cost=c["theta"]*c["beta_l"]*c["priority"][i]/(c["t_ref"]*ptotal))
        mdl.row(f"completion_{i}",[(C,1)]+[(a,-q["completion"]) for ii,j,k,q,a,d in pairs if ii==i],0,0)
        mdl.row(f"duration_{i}",[(T,1)]+[(d,-q["duration"]) for ii,j,k,q,a,d in pairs if ii==i],lb=0)
        mdl.row(f"late_{i}",[(L,1),(C,-1)],lb=-c["deadlines_min"][i])
    service_minutes=sum(c["service_min"])
    cost_lb=(c["energy_cost_per_wh"]*(c["service_w"]*service_minutes/60+c["takeoff_wh"]+c["landing_wh"])
             +min(t["air_cost_per_min"] for t in c["types"])*(service_minutes+c["takeoff_min"]+c["landing_min"])
             +c["launch_cost"])
    constant=(1-c["theta"])*cost_lb/c["c_ref"]
    return mdl,dict(z=z,y=y,constant=constant,weights=weights)


def local_neighborhood_bound(c,wind,zbar,radius,solver="highs",relax=True,seconds=120,weights=None):
    started=time.perf_counter();mdl,meta=build_oracle(c,wind,zbar,radius,relax,weights)
    res=solve_highs(mdl,relax,seconds) if solver=="highs" else solve_copt(mdl,relax,seconds)
    if res["status"]!="OPTIMAL":return dict(status=res["status"],lower_bound=None,seconds=time.perf_counter()-started)
    return dict(status="OPTIMAL",lower_bound=res["objective"]+meta["constant"],
                relaxation="LP" if relax else "MILP",solver=solver,best_bound=res.get("best_bound"),
                gap=res.get("gap"),variables=len(mdl.names),constraints=len(mdl.rows),
                weights=meta["weights"],seconds=time.perf_counter()-started)


class AdaptiveRadius:
    def __init__(self,start=3,minimum=0,min_binding_rate=.05,patience=2):
        self.radius=start;self.minimum=minimum;self.threshold=min_binding_rate;self.patience=patience
        self.bad=0;self.history=[]
    def observe(self,binding_rate,cuts_checked):
        self.bad=self.bad+1 if binding_rate<self.threshold else 0
        old=self.radius
        if self.bad>=self.patience and self.radius>self.minimum:self.radius-=1;self.bad=0
        self.history.append(dict(old_radius=old,new_radius=self.radius,binding_rate=binding_rate,
                                 cuts_checked=cuts_checked))
        return self.radius


def default_scarcity_weights(c):return scarcity_weights(c)
