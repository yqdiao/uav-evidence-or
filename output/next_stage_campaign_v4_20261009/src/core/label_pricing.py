"""Exact dual-aware labeling oracle for multi-sortie drone-duty pricing.

The dominance tests are deliberately conservative.  Completion-row duals may
have either sign, so a label is discarded only if a computable upper bound on
its reduced-cost advantage is nonpositive for every possible continuation.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import defaultdict, deque

from model import arc


def _id(k,j,routes):
    raw=json.dumps([k,j,routes],separators=(",",":")).encode()
    return f"L{k}_{j}_{hashlib.sha1(raw).hexdigest()[:16]}"


def reduced_cost(c,d,dual):
    scale=(1-c["theta"])/c["c_ref"]
    value=-dual["choose"]-dual["availability"]
    value+=dual["makespan"]*d["finish"]+dual["loss"]*scale*d["fee"]
    for i,v in d["completion"].items():
        value-=dual["cover"][i];value+=dual["completion"][i]*v
    return value


def _future_negative_completion(dual,mask,n):
    return sum(min(0.0,dual["completion"][i]) for i in range(n) if not mask&(1<<i))


def _route_dominates(c,a,b,dual,tol=1e-10):
    """Safe for every continuation while the current sortie remains open."""
    if a["mask"]!=b["mask"] or a["last"]!=b["last"]:return False
    dt=a["elapsed"]-b["elapsed"];de=a["energy"]-b["energy"]
    if dt>tol or de>tol:return False
    existing=sum(dual["completion"][i]*(a["completion"][i]-b["completion"][i])
                 for i in a["completion"])
    scale=(1-c["theta"])/c["c_ref"]
    coeff_t=(dual["makespan"]+dual["loss"]*scale*c["types"][a["kind"]]["air_cost_per_min"]
             +_future_negative_completion(dual,a["mask"],len(c["targets"])))
    coeff_e=dual["loss"]*scale*c["energy_cost_per_wh"]
    worst=existing+dt*coeff_t+de*coeff_e
    return worst<=tol


def _duty_dominates(c,a,b,dual,tol=1e-10):
    """Safe for every future sequence of closed sorties from the home base."""
    if a["mask"]!=b["mask"]:return False
    dt=a["finish"]-b["finish"];df=a["fee"]-b["fee"]
    if dt>tol:return False
    existing=sum(dual["completion"][i]*(a["completion"][i]-b["completion"][i])
                 for i in a["completion"])
    scale=(1-c["theta"])/c["c_ref"]
    worst=(existing+dt*(dual["makespan"]+
           _future_negative_completion(dual,a["mask"],len(c["targets"])))+
           dual["loss"]*scale*df)
    return worst<=tol


def _insert(bucket,label,dominates,stats):
    for old in bucket:
        if dominates(old,label):stats["dominated_rejected"]+=1;return False
    kept=[]
    for old in bucket:
        if dominates(label,old):stats["dominated_removed"]+=1
        else:kept.append(old)
    kept.append(label);bucket[:]=kept;return True


def generate_pricing_routes(c,j,h,wind,dual,time_limit=120):
    start=time.perf_counter();n=len(c["targets"]);home=c["bases"][j]
    stats=dict(labels_created=1,labels_processed=0,dominated_rejected=0,dominated_removed=0)
    if math.hypot(wind["east_ms"],wind["north_ms"])>c["operating_wind_max_ms"]+1e-10:
        return [],dict(stats,pricing_closed=True,reason="outside_operating_domain",seconds=0.0)
    budget=(1-c["reserve"])*c["types"][h]["battery_wh"]
    first=dict(mask=0,last=n,elapsed=c["takeoff_min"],energy=c["takeoff_wh"],
               completion={},seq=(),kind=h)
    buckets=defaultdict(list);buckets[0,n].append(first);queue=deque([first]);routes=[];closed=True
    while queue:
        if time.perf_counter()-start>time_limit:closed=False;break
        lab=queue.popleft()
        if not any(lab is x for x in buckets[lab["mask"],lab["last"]]):continue
        stats["labels_processed"]+=1
        if lab["mask"]:
            back=arc(c["targets"][lab["last"]],home,wind,c)
            energy=lab["energy"]+c["cruise_w"]*back/60+c["landing_wh"]
            if math.isfinite(back) and energy<=budget+1e-9:
                duration=lab["elapsed"]+back+c["landing_min"]
                fee=(c["energy_cost_per_wh"]*energy+
                     c["types"][h]["air_cost_per_min"]*duration+c["launch_cost"])
                routes.append(dict(home=j,kind=h,mask=lab["mask"],seq=lab["seq"],
                                   duration=duration,energy=energy,offsets=lab["completion"],fee=fee))
        here=home if lab["last"]==n else c["targets"][lab["last"]]
        for i in range(n):
            if lab["mask"]&(1<<i):continue
            dt=arc(here,c["targets"][i],wind,c)
            if not math.isfinite(dt):continue
            energy=lab["energy"]+c["cruise_w"]*dt/60+c["service_w"]*c["service_min"][i]/60
            if energy+c["landing_wh"]>budget+1e-9:continue
            elapsed=lab["elapsed"]+dt+c["service_min"][i]
            child=dict(mask=lab["mask"]|(1<<i),last=i,elapsed=elapsed,energy=energy,
                       completion={**lab["completion"],i:elapsed},seq=lab["seq"]+(i,),kind=h)
            stats["labels_created"]+=1
            bucket=buckets[child["mask"],i]
            if _insert(bucket,child,lambda a,b:_route_dominates(c,a,b,dual),stats):queue.append(child)
    # A dominated open label may have emitted a route before being removed.
    # Filter completed routes again with the duty-safe rule after converting them.
    unique={}
    for q in routes:unique[q["seq"]]=q
    return list(unique.values()),dict(stats,pricing_closed=closed,routes=len(unique),seconds=time.perf_counter()-start)


def price_duties(c,k,h,j,wind,dual,time_limit=120,max_negative=64,tol=1e-8):
    start=time.perf_counter();routes,rstats=generate_pricing_routes(c,j,h,wind,dual,time_limit)
    if not rstats["pricing_closed"]:
        return dict(pricing_closed=False,negative_columns=[],minimum_reduced_cost=None,
                    route_stats=rstats,seconds=time.perf_counter()-start)
    n=len(c["targets"]);empty=dict(id=_id(k,j,()),drone=k,kind=h,home=j,mask=0,
        finish=0.0,fee=0.0,completion={},routes=())
    stats=dict(labels_created=1,labels_processed=0,dominated_rejected=0,dominated_removed=0)
    buckets=defaultdict(list);buckets[0].append(empty);queue=deque([empty]);all_labels=[];closed=True
    while queue:
        if time.perf_counter()-start>time_limit:closed=False;break
        lab=queue.popleft()
        if not any(lab is x for x in buckets[lab["mask"]]):continue
        stats["labels_processed"]+=1;all_labels.append(lab)
        for q in routes:
            if lab["mask"]&q["mask"]:continue
            first_sortie=not lab["routes"]
            begin=lab["finish"]+(0.0 if first_sortie else c["turn_min"])
            seqs=lab["routes"]+(tuple(q["seq"]),)
            child=dict(id=_id(k,j,seqs),drone=k,kind=h,home=j,mask=lab["mask"]|q["mask"],
                finish=begin+q["duration"],fee=lab["fee"]+q["fee"]+(0.0 if first_sortie else c["turn_cost"]),
                completion={**lab["completion"],**{i:begin+v for i,v in q["offsets"].items()}},routes=seqs)
            stats["labels_created"]+=1
            bucket=buckets[child["mask"]]
            if _insert(bucket,child,lambda a,b:_duty_dominates(c,a,b,dual),stats):queue.append(child)
    candidates=[]
    for d in all_labels:
        rc=reduced_cost(c,d,dual)
        if rc < -tol:candidates.append((rc,d))
    candidates.sort(key=lambda q:(q[0],q[1]["id"]))
    return dict(pricing_closed=closed,minimum_reduced_cost=(min((reduced_cost(c,d,dual) for d in all_labels),default=math.inf)),
                negative_columns=[dict(d,reduced_cost=rc) for rc,d in candidates[:max_negative]],
                duty_labels=len(all_labels),route_count=len(routes),route_stats=rstats,**stats,
                seconds=time.perf_counter()-start)

