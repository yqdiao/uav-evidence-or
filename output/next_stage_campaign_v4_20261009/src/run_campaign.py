"""Fresh budget-matched front ends and end-to-end archived-input deployment timing."""
import sys,copy,json,time,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from pilot_runtime import BASE,OUT,POLICY,write_json,budget_snapshot,read_rows,LEDGER
import agent_tools
from agent_tools import context,validate_instance
from legacy_methods import SCHEMA,REVIEW,PATCH,rule_extract,compact_feedback,apply_patches,compare_revision
from run_extension import Session,FOCI,freeze
from instance_adapter import compile_instance,compile_named_scope,require
sys.path.insert(0,str(BASE/'src/core'))
from campaign_solver import solve_instance,clean_json,evaluate_deployment
from check_solution import check
from p0_benders import normalize_z,drone_kinds

GENERIC='Check exact quoted evidence and record identifiers, and preserve unresolved facts. Do not invent coordinates, weather or eligibility. Keep the same inputs and field schema.'

def audit(c,r):
 inc=r.get('incumbent')
 if inc is None:
  require(not r.get('certificate_valid') and not r.get('tolerance_certified'),'FALSE_CERTIFICATE')
  return {'checked':False,'reason':'no incumbent'}
 z=normalize_z(c,inc['z']);homes=[next(j for j in range(len(c['bases'])) if z[j,k]) for k in range(len(drone_kinds(c)))]
 ans=check(c,{'selected_bases':sorted(set(homes)),'home':homes,'scenarios':inc['solutions'],'objective':r['UB']})
 require(r['LB']<=r['UB']+1e-6,'BOUND_ORDER_FAILURE')
 if r['tolerance_certified']:require(r['UB']-r['LB']<=r['abs_tol']+r['rel_tol']*max(1,abs(r['UB']))+1e-9,'FALSE_TOLERANCE_CERTIFICATE')
 return {'checked':True,**ans,'selected_base_ids':[c['base_ids'][j] for j in sorted(set(homes))]}

def retrieve_context(event):
 manifest=json.loads((BASE/'data/source_manifest.json').read_text());docs=[json.loads(x) for x in (BASE/'data/development_corpus.jsonl').read_text().splitlines()]
 for s in manifest:
  if s['event_id']!=event or not s['time_admitted']:continue
  for key,h in [('raw_file','raw_sha256'),('text_file','text_sha256')]:
   require(hashlib.sha256((BASE/s[key]).read_bytes()).hexdigest()==s[h],'SOURCE_ARCHIVE_HASH_MISMATCH')
 agent_tools.DOCS=docs
 return context(event)

def overlap(trace):
 events=[];total=0
 for t in trace:
  if 'reply' not in t or not t['stage'].startswith('review_'):continue
  r=t['reply'];a,b=r['dispatch_monotonic'],r['finished_monotonic'];events.extend([(a,1),(b,-1)]);total+=b-a
 if not events:return {'peak_review_http_concurrency':0,'review_network_sum_seconds':0,'review_network_span_seconds':0}
 active=peak=0
 for _,change in sorted(events):active+=change;peak=max(peak,active)
 span=max(t[0] for t in events)-min(t[0] for t in events)
 return {'peak_review_http_concurrency':peak,'review_network_sum_seconds':total,'review_network_span_seconds':span,'network_sum_over_span':total/span}

def run(event,arm,rep):
 folder=OUT/'runs'/f'{event}_{arm}_r{rep}';rp=folder/'result.json'
 if rp.exists():return json.loads(rp.read_text())
 started=time.monotonic();s=None
 result={'event_id':event,'method':arm,'repetition':rep,'phase':'development_only','status':'RUNNING','semantic_accuracy':None,'regret':None}
 try:
  t=time.monotonic();shared=retrieve_context(event);result['archive_and_tools_seconds']=time.monotonic()-t;write_json(folder/'shared_context.json',shared)
  front=time.monotonic();reviews=[]
  if arm=='R':proposal=final=rule_extract(event)
  else:
   s=Session(event,f'{arm}_r{rep}',started)
   proposal,history=s.generate('proposal',SCHEMA,{'shared_tools':shared,'task':'Extract supported place/event records; retain unresolved aggregates, distinguish damaged, forecast and reopened sites.'})
   write_json(folder/'proposal.json',proposal);feedback=compact_feedback(proposal,event);write_json(folder/'deterministic_feedback.json',feedback)
   if arm=='S':
    for role,prompt in FOCI.items():
     review,history=s.generate('review_'+role,REVIEW,{'focus':prompt,'checks':feedback,'instruction':'Use the shared evidence and proposal already in this conversation. '+REVIEW},history=history,maximum=1600)
     reviews.append({'role':'same_agent_'+role,'review':review})
    patch,history=s.generate('revision',PATCH,{'instruction':PATCH,'task':'Revise using all previous reviews and deterministic checks.'},history=history)
   else:
    def review_role(role):
     child=Session(event,f'{arm}_r{rep}',started,s.quota);focus=FOCI[role]
     if (arm=='M_no_geo_role' and role=='geography') or (arm=='M_no_history_role' and role=='history'):focus=GENERIC
     review,_=child.generate('review_'+role,REVIEW,{'focus':focus,'proposal':proposal,'shared_tools':shared,'checks':feedback},maximum=1600)
     return role,review,child
    with ThreadPoolExecutor(max_workers=3) as pool:
     for role,review,child in pool.map(review_role,FOCI):
      s.calls+=child.calls;s.tokens+=child.tokens;s.trace.extend(child.trace);reviews.append({'role':role,'review':review})
    # Mask feedback but keep its three actual calls, inputs and allocated resource caps.
    supplied=[] if arm=='M_no_feedback' else reviews
    patch,_=s.generate('revision',PATCH,{'proposal':proposal,'shared_tools':shared,'reviews':supplied,'checks':feedback,
     'instruction':'Return justified field patches. Review messages are absent by this arm protocol.' if arm=='M_no_feedback' else 'Use evidence-supported review feedback.'})
   final=apply_patches(proposal,patch);write_json(folder/'patch.json',patch)
  write_json(folder/'proposal.json',proposal);write_json(folder/'final_proposal.json',final);write_json(folder/'reviews.json',reviews)
  result.update(frontend_status='COMPLETED',validation=validate_instance(final,event),revision=compare_revision(proposal,final),frontend_seconds=time.monotonic()-front,
   frontend_end_to_end_seconds=time.monotonic()-started,logical_stages=5 if s else 0,**overlap(s.trace if s else []))
  t=time.monotonic()
  try:
   compiled=compile_instance(event,final);result['complete_input_gate']='PASS'
  except Exception as gate_error:
   result.update(complete_input_gate='BLOCKED',complete_input_error=type(gate_error).__name__+': '+str(gate_error)[:200])
   compiled=compile_named_scope(event,final)
  write_json(folder/'compiled.json',compiled);result['compile_seconds']=time.monotonic()-t
  result['certificate_scope']=compiled.get('certificate_scope','FULL_ADMITTED_INSTANCE')
  result['excluded_record_count']=len(compiled.get('excluded_record_queue',[]))
  if compiled['status']=='NO_TASKS_PROPOSED':
   result.update(status='NO_TASKS_PROPOSED',LB=None,UB=None,certificate_valid=False,solver_dispatched=False)
  else:
   remaining=max(0,60-(time.monotonic()-started));result['solver_residual_budget_seconds']=remaining
   if remaining<0.05:result.update(status='PIPELINE_BUDGET_EXHAUSTED',LB=None,UB=None,certificate_valid=False,solver_dispatched=False)
   else:
    r=solve_instance(compiled['numeric_instance'],budget=remaining,workers=2,route_cap=500);t=time.monotonic();checked=audit(compiled['numeric_instance'],r)
    result['audit_seconds']=time.monotonic()-t;write_json(folder/'solver.json',clean_json(r))
    result.update(status=r['status'],solver_dispatched=True,numeric_hash=compiled['numeric_hash'],target_ids=compiled['numeric_instance']['target_ids'],
     independent_audit=checked,**{k:r.get(k) for k in ['LB','UB','absolute_gap','relative_gap','certificate_valid','tolerance_certified','seconds','scenario_calls','master_calls','certified_pairs']})
  if result['complete_input_gate']=='BLOCKED':
   result['scoped_solver_status']=result['status'];result['status']='SCOPED_'+result['status']
  result['full_input_certificate_valid']=result['complete_input_gate']=='PASS' and bool(result.get('certificate_valid'))
  result['full_pipeline_seconds']=time.monotonic()-started
  result['certificate_returned_within_60s']=bool(result.get('independent_audit',{}).get('checked') and result['full_pipeline_seconds']<=60)
  result['observed_certificate_returned_within_30s']=bool(result.get('independent_audit',{}).get('checked') and result['full_pipeline_seconds']<=30)
  result['timing_scope']='Cold archive hash/read + read-only tools + fresh front end + compiler + residual 60s LBBD + independent audit + intermediate writes; excludes final result JSON write. Source network archive preparation measured separately. 30s is observed latency, not a separate constrained solver run.'
 except Exception as exc:
  result.update(status='FAILED_OR_UNRESOLVED',error=type(exc).__name__+': '+str(exc)[:200],full_pipeline_seconds=time.monotonic()-started,certificate_valid=False)
 prefix=f'ext1_{event}_{arm}_r{rep}_'
 responses=[r for r in read_rows(LEDGER) if r['event']=='response' and r['call_id'].startswith(prefix)]
 result.update(calls=len(responses),tokens=sum(r['usage']['total_tokens'] for r in responses),actual_conservative_call_cost_cny=sum(r['usage_allowance_cny'] for r in responses),api_budget=budget_snapshot())
 write_json(folder/'trace.json',s.trace if s else []);write_json(rp,clean_json(result))
 print(json.dumps({k:result.get(k) for k in ['event_id','method','repetition','status','calls','tokens','full_pipeline_seconds','error','target_ids','UB','peak_review_http_concurrency']},ensure_ascii=False),flush=True)
 return result

def main():
 freeze();out=[]
 for rep in [1,2]:
  run('EXT_WIPHA_2019','R',rep);run('EXT_KOINU_2023','R',rep)
  arms=['R','S','M','M_no_geo_role','M_no_history_role','M_no_feedback']
  if rep==2:arms=['R']+list(reversed(arms[1:]))
  for arm in arms:
   out.append(run('EXT_RAGASA_2025',arm,rep));write_json(BASE/'results/frontend_summary.json',out)
 write_json(BASE/'results/budget_summary.json',budget_snapshot())
 print(json.dumps(budget_snapshot()),flush=True)
if __name__=='__main__':main()
