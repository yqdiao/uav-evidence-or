"""Execute only declared development instances; audit all returned certificates."""
from pathlib import Path
import copy,csv,json,math,sys,time
from instance_adapter import ROOT,read,save,compile_instance,ContractError,require,digest
sys.path.insert(0,str(ROOT/'src/core'))
import model
from campaign_solver import solve_instance,solve_linear,evaluate_deployment,clean_json
from check_solution import check as independent_check
from p0_benders import normalize_z,drone_kinds

def audit_incumbent(c,r):
    inc=r.get('incumbent')
    if inc is None:
        require(not r.get('certificate_valid') and not r.get('tolerance_certified'),'FALSE_CERTIFICATE')
        require(r.get('UB') is None or not math.isfinite(r['UB']),'FINITE_UB_WITHOUT_INCUMBENT')
        return {'checked':False,'reason':'no incumbent'}
    z=normalize_z(c,inc['z']);nk=len(drone_kinds(c))
    homes=[next(j for j in range(len(c['bases'])) if z[j,k]) for k in range(nk)]
    sol={'selected_bases':sorted(set(homes)),'home':homes,'scenarios':inc['solutions'],'objective':r['UB']}
    ans=independent_check(c,sol)
    require(r['LB']<=r['UB']+1e-6,'BOUND_ORDER_FAILURE')
    if r['tolerance_certified']:require(r['UB']-r['LB']<=r['abs_tol']+r['rel_tol']*max(1,abs(r['UB']))+1e-9,'FALSE_TOLERANCE_CERTIFICATE')
    return {'checked':True,**ans,'selected_base_ids':[c['base_ids'][j] for j in sol['selected_bases']], 'home_base_ids':[c['base_ids'][j] for j in homes]}

def run_pipeline(event='DEV_SAOLA_2023',method='M',budget=30.,workers=1):
    started=time.perf_counter();compiled=compile_instance(event,method)
    if compiled['status']=='NO_TASKS_PROPOSED':
        return {'event_id':event,'method':method,'status':'NO_TASKS_PROPOSED','solver_dispatched':False,'certificate_valid':False,
          'LB':None,'UB':None,'absolute_gap':None,'semantic_validity':'not established','numeric_hash':compiled['numeric_hash'],
          'pipeline_seconds':time.perf_counter()-started,'reason':'Empty proposal is not proof that no real tasks exist; core requires nonempty tasks.'}
    c=compiled['numeric_instance'];remaining=max(0.,budget-(time.perf_counter()-started))
    r=solve_instance(c,budget=remaining,workers=workers,route_cap=500)
    audit_started=time.perf_counter();audit=audit_incumbent(c,r);audit_seconds=time.perf_counter()-audit_started
    elapsed=time.perf_counter()-started
    return clean_json({**r,'event_id':event,'method':method,'solver_dispatched':True,'numeric_hash':compiled['numeric_hash'],
      'development_scope':'official report proposals + current OSM representative points + synthetic deployment/aircraft assumptions',
      'independent_audit':audit,'compile_seconds':compiled['compile_seconds'],'offline_audit_seconds':audit_seconds,
      'requested_pipeline_budget_seconds':budget,'pipeline_seconds':elapsed,'pipeline_overrun_seconds':max(0,elapsed-budget),
      'certificate_returned_by_deadline':audit['checked'] and elapsed<=budget,
      'certificate_scope':'conditional optimization certificate for this numerical instance only',
      'timing_scope':'cold compiler, solver, worker cleanup, independent in-memory result audit; excludes final JSON writing and historical cached Agent/retrieval calls',
      'source_lineage':compiled['lineage'],'remaining_real_world_limitations':compiled['remaining_real_world_limitations']})

def integration():
    protocol=read('configs/run_protocol.json');summary=[];solved={}
    for e in ['DEV_SAOLA_2023','DEV_YAGI_2024']:
        for meth in ['R','S','M']:
            x=read(f'data/compiled/{e}_{meth}.json');key=x['numeric_hash']
            if key in solved:
                original=solved[key];r={'event_id':e,'method':meth,'status':original['status'],'numeric_hash':key,'execution':'reused_identical_numeric_instance','reused_from':original['path'],'LB':original['LB'],'UB':original['UB'],'certificate_valid':original['certificate_valid'],'not_an_independent_method_run':True}
            else:
                r=run_pipeline(e,meth,protocol['main_budget_seconds']);path=f'results/integration/{e}_{meth}.json';save(path,r)
                solved[key]={'status':r['status'],'path':path,'LB':r['LB'],'UB':r['UB'],'certificate_valid':r['certificate_valid']}
                r={'event_id':e,'method':meth,'execution':'executed' if r['solver_dispatched'] else 'skipped_empty','path':path,**{k:r.get(k) for k in ['status','numeric_hash','LB','UB','absolute_gap','certificate_valid','pipeline_seconds','certificate_returned_by_deadline']}}
            summary.append(r);print(e,meth,r['status'],r.get('UB'),flush=True)
    save('results/integration_summary.json',summary)
    x=read('data/compiled/DEV_SAOLA_2023_R.json');c=x['numeric_instance'];r=read('results/integration/DEV_SAOLA_2023_R.json')
    require(r.get('incumbent') is not None,'MAIN_NO_INCUMBENT')
    evaluate=copy.deepcopy(c);evaluate['winds']=x['evaluation_winds'];ev=evaluate_deployment(evaluate,r['incumbent']['z'],protocol['evaluation_budget_seconds'])
    save('results/conditional_future_evaluation.json',clean_json({'scope':'same assumed task geometry and sites, future reanalysis vectors, conditional <=10m/s; no human reference regret',
        'future_wind_audit':x['wind_audit'],'deployment_z':r['incumbent']['z'],'evaluation':ev,'real_deployment_regret':None}))
    mono_start=time.perf_counter();deadline=mono_start+protocol['monolithic_budget_seconds'];old=model.ROUTE_DEADLINE
    try:
        model.ROUTE_DEADLINE=deadline;mdl,meta=model.build(c,cap=500);require(meta['complete'],'MONOLITHIC_RESTRICTED_ROUTES')
        rr=solve_linear(mdl,False,deadline);decoded=model.decode(c,meta,rr)
        check=independent_check(c,decoded) if decoded else None
        rr.pop('x',None)
        if rr['status']=='OPTIMAL' and r['tolerance_certified']:require(abs(rr['objective']-r['UB'])<1e-6,'MONOLITHIC_LBBD_MISMATCH')
        save('results/monolithic_comparison.json',clean_json({'status':rr['status'],'monolithic':rr,'independent_audit':check,'lbbd_status':r['status'],'lbbd_UB':r['UB'],'absolute_difference':None if rr['objective'] is None else abs(rr['objective']-r['UB']),'seconds_including_preprocessing':time.perf_counter()-mono_start,'complete_routes':meta['complete'],'rows':len(mdl.rows),'variables':len(mdl.names)}))
    finally:model.ROUTE_DEADLINE=old

def deadlines():
    protocol=read('configs/run_protocol.json');out=[]
    for rep in range(protocol['repetitions']):
        for budget in protocol['deadline_budgets_seconds']:
            for workers in (protocol['workers'] if rep==0 else list(reversed(protocol['workers']))):
                r=run_pipeline(budget=budget,workers=workers);name=f'rep{rep+1}_B{budget}_W{workers}'
                save(f'results/deadlines/{name}.json',r)
                keep=['status','LB','UB','absolute_gap','relative_gap','certificate_valid','certificate_returned_by_deadline','compile_seconds','seconds','pipeline_seconds','pipeline_overrun_seconds','first_feasible_seconds','certified_pairs','master_calls','scenario_calls']
                out.append({'run':name,'repetition':rep+1,'budget':budget,'workers':workers,**{k:r.get(k) for k in keep}})
                save('results/deadline_summary.json',out)
                print(name,r['status'],r['UB'],round(r['pipeline_seconds'],4),flush=True)
    p=ROOT/'results/deadline_summary.csv'
    with p.open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['integration','deadlines']);args=p.parse_args()
    (integration if args.stage=='integration' else deadlines)()
