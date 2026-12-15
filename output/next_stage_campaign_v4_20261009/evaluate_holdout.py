"""Post-decision holdout evaluation; target-future winds never enter front-end calls."""
from pathlib import Path
import sys,json,copy,time
BASE=Path(__file__).parent.resolve();sys.path.insert(0,str(BASE/'src'));sys.path.insert(0,str(BASE/'src/core'))
from pilot_runtime import write_json
from old_instance_adapter import wind_inputs
from campaign_solver import solve_scenario,risk,clean_json
from run_campaign import audit


def main():
 m,training,evaluation,wind_audit=wind_inputs('EXT_RAGASA_2025')
 folder=BASE/'results/campaign/runs/EXT_RAGASA_2025_R_r1'
 compiled=json.loads((folder/'compiled.json').read_text());deployment=json.loads((folder/'solver.json').read_text())['incumbent']['z']
 c=copy.deepcopy(compiled['numeric_instance']);c['winds']=evaluation
 start=time.perf_counter();deadline=start+20;answers=[solve_scenario(c,i,deployment,deadline) for i in range(len(evaluation))]
 lower=risk(c,[a['q_lb'] for a in answers]);upper=risk(c,[a['q_ub'] for a in answers]);all_opt=all(a.get('integer_certified') for a in answers)
 numerical={'LB':lower['objective'],'UB':upper['objective'],'tolerance_certified':all_opt,'abs_tol':1e-7,'rel_tol':1e-7,
  'incumbent':{'z':deployment,'solutions':[a['solution'] for a in answers]}}
 verified=audit(c,numerical)
 out=clean_json({'event_id':'EXT_RAGASA_2025','status':'OPTIMAL_FIXED_DEPLOYMENT' if all_opt else 'FIXED_DEPLOYMENT_INTERVAL',
  'source_decision_run':str(folder.relative_to(BASE)),'decision_numeric_hash':compiled['numeric_hash'],'fixed_deployment_z':deployment,
  'future_wind_source':m['evaluation_file'],'future_wind_sha256':m['evaluation_file_sha256'],'future_wind_audit':wind_audit,
  'scenario_results':answers,'lower':lower,'upper':upper,'independent_audit':verified,'seconds':time.perf_counter()-start,
  'scope':'Offline fixed-deployment recourse evaluation on six target-future hourly static <=10m/s vectors, same named-point/abstract-site/aircraft assumptions; not a dynamic flight trace or human-reference regret.',
  'future_used_in_decision':False,'human_reference_regret':None})
 write_json(BASE/'results/offline_holdout_evaluation.json',out)
 write_json(BASE/'results/offline_holdout_empty_events.json',[{'event_id':e,'status':'NO_TASKS_PROPOSED','decision_evaluated':False,'future_coverage_hours':6} for e in ['EXT_WIPHA_2019','EXT_KOINU_2023']])
 print(json.dumps({'status':out['status'],'future_objective_lower':lower['objective'],'future_objective_upper':upper['objective'],'independent_check':verified['passed'],'seconds':out['seconds']}))
if __name__=='__main__':main()
