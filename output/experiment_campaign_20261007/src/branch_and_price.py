"""Proof-scale assignment-branch-and-price with exact complete-pool leaf checks.

Node LPs are solved by dual-aware labeling.  Branches fix target--drone
assignments, which preserves the pricing structure.  Once all assignments are
integral, the remaining route-order integrality is certified with the complete
duty pool.  This is an exact validation implementation; replacing the leaf
enumeration by nested route branching is still required for large instances.
"""
from __future__ import annotations

import copy
import heapq
import math
import time

from duty_column_generation import (_initial_pool, _solve, build_duty_master,
                                    enumerate_duties)
from label_pricing import price_duties
from p0_benders import drone_kinds, normalize_z, validate_first_stage
from structural_cuts import recourse_feasible_by_singletons


def _build_node(c,z,pool,decisions,phase1,relax=True):
    mdl,meta=build_duty_master(c,z,pool,relax)
    if phase1:mdl.cost=[0.0]*len(mdl.cost)
    branch_rows=[];art=[]
    for (i,k),value in sorted(decisions.items()):
        terms=[]
        for d in pool[k]:
            if d["mask"]&(1<<i):terms.append((meta["lam"][k,d["id"]],1))
        if phase1:
            ap=mdl.var(f"artp_{i}_{k}",cost=1);am=mdl.var(f"artm_{i}_{k}",cost=1)
            terms.extend([(ap,1),(am,-1)]);art.extend([ap,am])
        row=mdl.row(f"branch_assign_{i}_{k}",terms,value,value)
        branch_rows.append(dict(row=row,target=i,drone=k,value=value))
    meta.update(branch_rows=branch_rows,art=art)
    return mdl,meta


def _dual(c,result,meta,k,j):
    branch=[0.0]*len(c["targets"])
    for q in meta["branch_rows"]:
        if q["drone"]==k:branch[q["target"]]+=result["row_marginals"][q["row"]]
    return dict(choose=result["row_marginals"][meta["rows"]["choose"][k]],
        availability=result["row_marginals"][meta["rows"]["availability"][j,k]],
        makespan=result["row_marginals"][meta["rows"]["makespan"][k]],
        loss=result["row_marginals"][meta["rows"]["loss"]],
        cover=[result["row_marginals"][meta["rows"]["cover"][i]]+branch[i]
               for i in range(len(c["targets"]))],
        completion=[result["row_marginals"][meta["rows"]["completion"][i]]
                    for i in range(len(c["targets"]))])


def solve_node_lp(c,wind,z,decisions,pool,solver="highs",seconds=120,max_iterations=100):
    logs=[];started=time.perf_counter()
    for phase1 in (True,False):
        for it in range(1,max_iterations+1):
            mdl,meta=_build_node(c,z,pool,decisions,phase1,True);res=_solve(mdl,True,solver,seconds)
            if res["status"]!="OPTIMAL":return dict(status=res["status"],pool=pool,logs=logs)
            pool_keys={(k,d["home"],d["routes"]) for k,ds in pool.items() for d in ds}
            priced=[];closed=True;stats=[]
            for k,h in enumerate(drone_kinds(c)):
                for j in range(len(c["bases"])):
                    pr=price_duties(c,k,h,j,wind,_dual(c,res,meta,k,j),seconds,256)
                    closed &= pr["pricing_closed"]
                    stats.append(dict(k=k,j=j,min_rc=pr["minimum_reduced_cost"],labels=pr.get("duty_labels"),
                                      dominated=pr.get("dominated_rejected",0)+pr.get("dominated_removed",0)))
                    for d in pr["negative_columns"]:
                        if (k,j,d["routes"]) not in pool_keys:priced.append((d["reduced_cost"],k,d))
            priced.sort(key=lambda q:q[0])
            logs.append(dict(phase=1 if phase1 else 2,iteration=it,objective=res["objective"],
                             negative=len(priced),pricing_closed=closed,pricing=stats))
            if not closed:return dict(status="PRICING_LIMIT",pool=pool,logs=logs)
            if not priced:break
            for _,k,d in priced:pool[k].append(d)
        else:return dict(status="ITERATION_LIMIT",pool=pool,logs=logs)
        if phase1:
            if res["objective"]>1e-8:return dict(status="INFEASIBLE",pool=pool,logs=logs)
            continue
        x=res["x"]
        assignment={(i,k):sum(x[meta["lam"][k,d["id"]]] for d in pool[k] if d["mask"]&(1<<i))
                    for i in range(len(c["targets"])) for k in range(len(drone_kinds(c)))}
        return dict(status="OPTIMAL",bound=res["objective"],assignment=assignment,
                    pool=pool,logs=logs,result=res,meta=meta,seconds=time.perf_counter()-started)


def _leaf_integer(c,z,universe,decisions,solver,seconds):
    mdl,meta=_build_node(c,z,universe,decisions,False,False);res=_solve(mdl,False,solver,seconds)
    return res


def solve_branch_and_price(c,wind,z,solver="highs",seconds=120,max_nodes=10000):
    z=validate_first_stage(c,normalize_z(c,z));started=time.perf_counter()
    if not recourse_feasible_by_singletons(c,wind,z):return dict(status="INFEASIBLE")
    root_pool=_initial_pool(c,wind,z);universe=enumerate_duties(c,wind)
    queue=[];counter=0;heapq.heappush(queue,(-math.inf,counter,{},root_pool));best=math.inf;incumbent=None
    logs=[];nodes=0
    while queue and nodes<max_nodes:
        inherited,cid,decisions,pool=heapq.heappop(queue)
        if inherited>=best-1e-8:continue
        node=solve_node_lp(c,wind,z,decisions,copy.deepcopy(pool),solver,seconds)
        nodes+=1
        logs.append(dict(node=cid,depth=len(decisions),status=node["status"],
                         bound=node.get("bound"),decisions={f"{i},{k}":v for (i,k),v in decisions.items()},
                         cg_iterations=len(node.get("logs",[]))))
        if node["status"]=="INFEASIBLE":continue
        if node["status"]!="OPTIMAL":return dict(status="UNVERIFIED",reason=node["status"],logs=logs)
        bound=node["bound"]
        if bound>=best-1e-8:continue
        fractional=[(abs(v-.5),i,k,v) for (i,k),v in node["assignment"].items() if 1e-7<v<1-1e-7]
        if not fractional:
            leaf_decisions=dict(decisions)
            for (i,k),v in node["assignment"].items():leaf_decisions[i,k]=int(v>.5)
            exact=_leaf_integer(c,z,universe,leaf_decisions,solver,seconds)
            if exact["status"]=="OPTIMAL" and exact["objective"]<best:
                best=exact["objective"];incumbent=dict(objective=best,
                    assignment={f"{i},{k}":v for (i,k),v in leaf_decisions.items()})
            elif exact["status"] not in ("OPTIMAL","INFEASIBLE"):
                return dict(status="UNVERIFIED",reason="leaf integer not certified",logs=logs)
            continue
        _,i,k,v=min(fractional)
        for fix in (0,1):
            child=dict(decisions);child[i,k]=fix;counter+=1
            heapq.heappush(queue,(bound,counter,child,node["pool"]))
    status="OPTIMAL" if not queue and incumbent is not None else ("INFEASIBLE" if not queue else "NODE_LIMIT")
    return dict(status=status,objective=None if incumbent is None else best,incumbent=incumbent,
                nodes=nodes,remaining_nodes=len(queue),logs=logs,seconds=time.perf_counter()-started,
                pricing="dual-aware exact labeling at every branch node",
                integer_certificate="complete duty-pool MILP at assignment-integral leaves",
                large_scale_limitation="replace complete-pool leaf check with nested route branching")

