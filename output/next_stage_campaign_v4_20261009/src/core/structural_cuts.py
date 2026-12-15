"""Problem-specific feasibility characterization and neighborhood lower cuts."""
from __future__ import annotations

import math
from math import lcm

from p0_benders import arc, drone_kinds, independent_check, normalize_z


def singleton(c,wind,j,h,i):
    out=arc(c["bases"][j],c["targets"][i],wind,c)
    back=arc(c["targets"][i],c["bases"][j],wind,c)
    if not math.isfinite(out+back):return None
    energy=(c["takeoff_wh"]+c["landing_wh"]+c["cruise_w"]*(out+back)/60+
            c["service_w"]*c["service_min"][i]/60)
    if energy>(1-c["reserve"])*c["types"][h]["battery_wh"]+1e-9:return None
    completion=c["takeoff_min"]+out+c["service_min"][i]
    duration=completion+back+c["landing_min"]
    fee=(c["energy_cost_per_wh"]*energy+c["types"][h]["air_cost_per_min"]*duration+
         c["launch_cost"])
    return dict(home=j,kind=h,target=i,completion=completion,duration=duration,energy=energy,fee=fee)


def singleton_gamma(c,wind):
    """Gamma_i={(j,k): drone k can execute the singleton closed route to i}."""
    hs=drone_kinds(c);out=[set() for _ in c["targets"]]
    for i in range(len(c["targets"])):
        for j in range(len(c["bases"])):
            for k,h in enumerate(hs):
                if singleton(c,wind,j,h,i) is not None:out[i].add((j,k))
    return out


def recourse_feasible_by_singletons(c,wind,z):
    z=normalize_z(c,z);gamma=singleton_gamma(c,wind)
    return all(any(z[j,k] for j,k in g) for g in gamma)


def coverage_cuts(c,wind,scenario_id=None):
    cuts=[]
    for i,gamma in enumerate(singleton_gamma(c,wind)):
        cuts.append(dict(kind="COVERAGE",sense=">=",rhs=1.0,constant=0.0,
                         scenario_id=scenario_id,target=i,
                         coefficients={f"{j},{k}":1.0 for j,k in sorted(gamma)},
                         gamma_size=len(gamma),source="exact_singleton_feasibility_characterization"))
    return cuts


def construct_singleton_recourse(c,wind,z):
    """Construct the sufficiency proof as an independently checkable schedule."""
    z=normalize_z(c,z);hs=drone_kinds(c)
    homes={k:next(j for j in range(len(c["bases"])) if z[j,k]) for k in range(len(hs))}
    assigned={k:[] for k in range(len(hs))}
    for i in range(len(c["targets"])):
        choices=[]
        for k,h in enumerate(hs):
            q=singleton(c,wind,homes[k],h,i)
            if q is not None:choices.append((len(assigned[k]),q["duration"],k,q))
        if not choices:return None
        _,_,k,q=min(choices);assigned[k].append(q)
    routes=[];done={};late=[0.0]*len(c["targets"]);ends=[0.0]*len(hs);fee=0.0
    for k,h in enumerate(hs):
        for r,q in enumerate(assigned[k]):
            start=ends[k]+(c["turn_min"] if r else 0.0);finish=start+q["duration"]
            routes.append(dict(drone=k,kind=h,slot=r,home=homes[k],targets=[q["target"]],
                               start_min=start,finish_min=finish))
            done[q["target"]]=start+q["completion"];ends[k]=finish
            fee+=q["fee"]+(c["turn_cost"] if r else 0.0)
    for i in range(len(late)):late[i]=max(0.0,done[i]-c["deadlines_min"][i])
    finish=max(ends);meanlate=sum(c["priority"][i]*late[i] for i in range(len(late)))/sum(c["priority"])
    loss=c["theta"]*(finish+c["beta_l"]*meanlate)/c["t_ref"]+(1-c["theta"])*fee/c["c_ref"]
    sol=dict(routes=routes,completion_min=[done[i] for i in range(len(done))],
             tardiness_min=late,finish_min=finish,loss=loss)
    independent_check(c,wind,z,sol)
    return sol


def relocation_distance(z,zbar):
    """Number of drones whose home changes; half the binary Hamming distance."""
    return .5*sum(z[key]!=zbar[key] for key in zbar)


def scarcity_weights(c):
    """Positive integer relocation weights; rarer types receive larger weight."""
    counts=[t["count"] for t in c["types"] if t["count"]>0]
    scale=1
    for q in counts:scale=lcm(scale,q)
    hs=drone_kinds(c)
    return {k:scale//c["types"][h]["count"] for k,h in enumerate(hs)}


def weighted_relocation_distance(z,zbar,weights):
    return .5*sum(weights[k]*(z[j,k]!=zbar[j,k]) for j,k in zbar)


def neighborhood_lower_cut(zbar,radius,neighborhood_lb,global_lb=0.0,
                           scenario_id=None,scenario_index=None,weights=None):
    """Valid lower cut over a relocation neighborhood.

    If Q(z)>=neighborhood_lb whenever d(z,zbar)<=radius and Q(z)>=global_lb
    globally, then
      theta >= neighborhood_lb - (neighborhood_lb-global_lb)/(radius+1)*d
    is globally valid and remains strictly above global_lb throughout the
    entire radius-r neighborhood when neighborhood_lb>global_lb.
    """
    if radius<0 or int(radius)!=radius:raise ValueError("radius must be a nonnegative integer")
    if neighborhood_lb<global_lb-1e-12:raise ValueError("neighborhood LB below global LB")
    slope=(neighborhood_lb-global_lb)/(radius+1)
    weights=weights or {k:1 for j,k in zbar}
    ones=sum(weights[k]*v for (j,k),v in zbar.items())
    # d=0.5*(ones-sum_{ones}z+sum_{zeros}z)
    constant=neighborhood_lb-.5*slope*ones
    coef={(j,k):(.5*slope*weights[k] if val else -.5*slope*weights[k])
          for (j,k),val in zbar.items()}
    return dict(kind="NEIGHBORHOOD_LB",sense="theta>=",constant=constant,
                coefficients={f"{j},{k}":a for (j,k),a in coef.items()},
                scenario_id=scenario_id,scenario_index=scenario_index,radius=radius,
                neighborhood_lower_bound=neighborhood_lb,global_lower_bound=global_lb,
                source_center=[zbar[key] for key in sorted(zbar)],weights=weights)


def eval_affine_cut(cut,z):
    return cut["constant"]+sum(a*z[tuple(map(int,key.split(",")))]
                               for key,a in cut["coefficients"].items())


def structural_loss_lower_bound(c,wind,z):
    """Fast positive lower bound using singleton timing and unavoidable service cost."""
    z=normalize_z(c,z);hs=drone_kinds(c);earliest=[];closed=[]
    for i in range(len(c["targets"])):
        candidates=[singleton(c,wind,j,hs[k],i) for j,k in z if z[j,k]]
        candidates=[q for q in candidates if q is not None]
        if not candidates:return math.inf
        earliest.append(min(q["completion"] for q in candidates))
        closed.append(min(q["duration"] for q in candidates))
    t_lb=max(closed)
    late=[max(0.0,earliest[i]-c["deadlines_min"][i]) for i in range(len(earliest))]
    meanlate=sum(c["priority"][i]*late[i] for i in range(len(late)))/sum(c["priority"])
    service_minutes=sum(c["service_min"])
    cost_lb=(c["energy_cost_per_wh"]*(c["service_w"]*service_minutes/60+c["takeoff_wh"]+c["landing_wh"])
             +min(t["air_cost_per_min"] for t in c["types"])*(service_minutes+c["takeoff_min"]+c["landing_min"])
             +c["launch_cost"])
    return c["theta"]*(t_lb+c["beta_l"]*meanlate)/c["t_ref"]+(1-c["theta"])*cost_lb/c["c_ref"]


def enumerated_neighborhood_bound(c,wind,zbar,radius,patterns):
    """Proof-scale oracle: min of valid structural LBs over a whole neighborhood.

    This is exact for the auxiliary lower-bounding function, not for Q itself.
    It is intentionally enumerative and is used for unit tests and calibration;
    a large-scale implementation should solve an equivalent local relaxation.
    """
    vals=[]
    for z in patterns:
        z=normalize_z(c,z)
        if relocation_distance(z,zbar)<=radius+1e-12:
            vals.append((structural_loss_lower_bound(c,wind,z),z))
    if not vals:raise ValueError("empty first-stage neighborhood")
    value,zstar=min(vals,key=lambda q:q[0])
    return dict(lower_bound=value,witness=zstar,patterns_checked=len(vals),
                oracle="enumerated minimum of structural recourse lower bound")
