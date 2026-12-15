import copy,json,time
from pathlib import Path
from campaign_solver import solve_linear,solve_scenario,save_json
from p0_benders import build_subproblem,eval_cut,lp_cut
from p0_micro_truth import feasible_z,recourse
R=Path(__file__).resolve().parents[1]
c=json.loads((R/'data/references/uniform_A.json').read_text());z=feasible_z(c)[0]
mdl,meta=build_subproblem(c,0,z,relax=True)
a=solve_linear(mdl,True,time.perf_counter()+10)
small=len(mdl.names)
while len(mdl.names)<=5000:mdl.var(f'fixed_zero_{len(mdl.names)}',ub=0)
b=solve_linear(mdl,True,time.perf_counter()+10)
assert a['status']==b['status']=='OPTIMAL'
assert abs(a['objective']-b['objective'])<1e-7
cut=lp_cut(b,meta)
assert abs(eval_cut(cut,z)-b['objective'])<1e-7
d=json.loads((R/'data/E2/MAC_proxy_A__P2_added_targets__1__42000.json').read_text())
z=feasible_z(d)[0];truth=recourse(d,d['winds'][0],z)
r=solve_scenario(d,0,z,time.perf_counter()+20)
assert truth['status']==r['status']=='OPTIMAL'
assert abs(truth['best']['loss']-r['q_ub'])<1e-7
limited=copy.deepcopy(d);limited['max_subproblem_variables']=10
guard=solve_scenario(limited,0,z,time.perf_counter()+5)
assert guard['status']=='MODEL_LIMIT'
save_json(R/'results/sparse_guard_checks.json',dict(status='PASS',dense_variables=small,
    sparse_variables=len(mdl.names),dense_objective=a['objective'],sparse_objective=b['objective'],
    sparse_cut_interpolation=True,four_target_truth=truth['best']['loss'],four_target_milp=r['q_ub'],
    resource_guard=guard['status']))
print('PASS',flush=True)
