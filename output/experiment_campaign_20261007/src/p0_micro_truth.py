"""Independent complete micro enumeration rebuilt for the 2026-10-07 campaign.

The historical archive imported this module but did not contain it. This is a
new implementation, not recovery of the missing historical source. It imports
neither model.py nor the MILP builder. Valid for the declared uniform static
wind model; intended for very small instances only.
"""
import itertools
import math


def kinds(c):
    return [h for h,t in enumerate(c["types"]) for _ in range(t["count"])]


def feasible_z(c):
    kinds = [h for h,t in enumerate(c["types"]) for _ in range(t["count"])]
    ans = []
    for selected in itertools.combinations(range(len(c["bases"])), c["p"]):
        for homes in itertools.product(selected, repeat=len(kinds)):
            if any(not any(homes[k] == j and kinds[k] == h
                           for k in range(len(kinds)))
                   for j in selected for h in range(len(c["types"]))):
                continue
            ans.append({(j,k):int(homes[k] == j)
                        for j in range(len(c["bases"])) for k in range(len(kinds))})
    return ans


def _leg(a,b,w,c):
    """Solve ||displacement - wind*t|| = airspeed*t for positive flight time."""
    dx,dy = b[0]-a[0],b[1]-a[1]
    d2 = dx*dx+dy*dy
    if not d2:
        return 0.0
    wx,wy = w["east_ms"],w["north_ms"]
    aa = c["speed_ms"]**2-wx*wx-wy*wy
    if aa <= 0:
        return math.inf
    dot = dx*wx+dy*wy
    seconds = (-dot+math.sqrt(dot*dot+aa*d2))/aa
    return seconds/60


def _route(c,j,h,w,seq):
    if math.hypot(w["east_ms"],w["north_ms"]) > c["operating_wind_max_ms"]+1e-10:
        return None
    previous = c["bases"][j]
    duration = c["takeoff_min"]
    energy = c["takeoff_wh"]
    offsets = {}
    for i in seq:
        dt = _leg(previous,c["targets"][i],w,c)
        if not math.isfinite(dt):
            return None
        duration += dt+c["service_min"][i]
        energy += (c["cruise_w"]*dt+c["service_w"]*c["service_min"][i])/60
        offsets[i] = duration
        previous = c["targets"][i]
    dt = _leg(previous,c["bases"][j],w,c)
    duration += dt+c["landing_min"]
    energy += c["cruise_w"]*dt/60+c["landing_wh"]
    if not math.isfinite(energy) or energy > (1-c["reserve"])*c["types"][h]["battery_wh"]+1e-9:
        return None
    fee = (energy*c["energy_cost_per_wh"]+
           duration*c["types"][h]["air_cost_per_min"]+c["launch_cost"])
    return dict(seq=list(seq),duration=duration,energy=energy,offsets=offsets,fee=fee)


def drone_plans(c,j,h,w):
    yield dict(mask=0,routes=[],completion={},finish=0.0,fee=0.0)
    n = len(c["targets"])
    for size in range(1,n+1):
        for seq in itertools.permutations(range(n),size):
            for separators in range(1 << (size-1)):
                blocks=[]; begin=0
                for pos in range(size-1):
                    if separators & (1 << pos):
                        blocks.append(seq[begin:pos+1]); begin=pos+1
                blocks.append(seq[begin:])
                routes=[]; finish=0.0; fee=0.0; completion={}
                for block in blocks:
                    q=_route(c,j,h,w,block)
                    if q is None:
                        break
                    start=finish+(c["turn_min"] if routes else 0.0)
                    completion.update({i:start+t for i,t in q["offsets"].items()})
                    fee += q["fee"]+(c["turn_cost"] if routes else 0.0)
                    finish=start+q["duration"]
                    routes.append(q)
                else:
                    yield dict(mask=sum(1 << i for i in seq),routes=routes,
                               completion=completion,finish=finish,fee=fee)


def recourse(c,w,z):
    n=len(c["targets"])
    if n > 5:
        raise ValueError("Independent exhaustive truth is limited to five targets")
    kinds=[h for h,t in enumerate(c["types"]) for _ in range(t["count"])]
    def bit(j,k):
        return z.get((j,k),z.get(f"{j},{k}",0)) if isinstance(z,dict) else z[j*len(kinds)+k]
    homes=[next(j for j in range(len(c["bases"])) if bit(j,k)) for k in range(len(kinds))]
    pools=[list(drone_plans(c,homes[k],h,w)) for k,h in enumerate(kinds)]
    full=(1 << n)-1; best=None; leaves=0
    def visit(k,mask,finish,fee,completion,plans):
        nonlocal best,leaves
        if k == len(kinds):
            if mask != full:
                return
            leaves+=1
            late=[max(0.0,completion[i]-c["deadlines_min"][i]) for i in range(n)]
            avg=sum(c["priority"][i]*late[i] for i in range(n))/sum(c["priority"])
            loss=c["theta"]*(finish+c["beta_l"]*avg)/c["t_ref"]+(1-c["theta"])*fee/c["c_ref"]
            if best is None or loss < best["loss"]:
                best=dict(loss=loss,finish=finish,fee=fee,completion=completion,
                          tardiness=late,plans=plans)
            return
        for plan in pools[k]:
            if not mask & plan["mask"]:
                visit(k+1,mask|plan["mask"],max(finish,plan["finish"]),fee+plan["fee"],
                      {**completion,**plan["completion"]},plans+[plan])
    visit(0,0,0.0,0.0,{},[])
    return dict(status="OPTIMAL" if best is not None else "INFEASIBLE",
                best=best,complete_schedules_enumerated=leaves)


def truth_table(c):
    rows=[]
    for zi,z in enumerate(feasible_z(c)):
        for oi,w in enumerate(c["winds"]):
            rows.append(dict(deployment_index=zi,scenario_index=oi,**recourse(c,w,z)))
    return rows
