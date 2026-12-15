"""Three targeted engineering replays, not a new R/S/M performance comparison."""
from pathlib import Path
from datetime import datetime, timedelta
import csv
import json
import math
from pilot_runtime import BASE, OUT, Client, write_json, budget_snapshot
from agent_tools import wind_manifest

event='DEV_SAOLA_2023'
folder=OUT/'runs'/(event+'_M')
proposal=json.loads((folder/'proposal.json').read_text())
reviews=json.loads((folder/'cross_reviews.json').read_text())
manifest=wind_manifest(event)
with (BASE/manifest['evaluation_file']).open() as f:rows=list(csv.DictReader(f))
t0=datetime.fromisoformat(manifest['T0']);end=t0+timedelta(hours=6)
times=[datetime.fromisoformat(r['timestamp_utc']) for r in rows]
facts={'T0_utc':t0.astimezone(times[0].tzinfo).isoformat(),'interval_left_open':t0.isoformat(),'interval_right_closed':end.isoformat(),
       'horizon_hours':(end-t0).total_seconds()/3600,'sample_count':len(times),
       'sample_times_utc':[t.isoformat() for t in times], 'all_samples_in_declared_interval':all(t0<t<=end for t in times),
       'first_to_last_sample_hours':(times[-1]-times[0]).total_seconds()/3600,
       'task_candidate_definition':'Candidate inspection demand at a target; independent of launch-site eligibility.',
       'site_eligibility_definition':'Eligibility for launch operations at a proposed base, with yes/no/unknown evidence.',
       'task_records':[r for r in proposal['records'] if r['task_candidate']],
       'bridge_count_arithmetic':{'three_plus_lotus':3+1,'reported_total':4,'counts_differ':False,
           'identity_note':'Equal cardinalities alone do not verify individual bridge identities.'}}
assert facts['sample_count']==6 and facts['horizon_hours']==6 and facts['all_samples_in_declared_interval']
assert all(r['site_eligibility']=='unknown' for r in facts['task_records'])
write_json(OUT/'review_repairs/deterministic_facts.json',facts)
client=Client();answers=[]
checks=[
    ('history',reviews['history'],['window_invalid','sample_count','horizon_hours'],{'window_invalid':False,'sample_count':6,'horizon_hours':6}),
    ('candidate_site',reviews['candidate_site'],['task_flag_implies_launch_eligibility','keep_inspection_candidates','launch_eligibility'],{'task_flag_implies_launch_eligibility':False,'keep_inspection_candidates':True,'launch_eligibility':'unknown'}),
    ('geography',reviews['geography'],['counts_differ','identities_verified'],{'counts_differ':False,'identities_verified':False})]
for role,review,fields,expected in checks:
    path=OUT/'review_repairs'/(role+'.json')
    if path.exists():answers.append(json.loads(path.read_text()));continue
    row={'role':role,'scope':'targeted development repair using deterministic facts, not human gold evaluation','expected_checks':expected}
    prompt='Return JSON only with the requested check fields plus retracted_claims and remaining_uncertainties. Reassess your prior review using the deterministic facts. The continuous evaluation interval and sampling instants are distinct. Inspection targets and launch sites are distinct schema types. Arithmetic does not establish geographic identity. Do not alter source data or assert site eligibility.'
    try:
        reply=client.complete('v3_repair_'+role,[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'prior_review':review,'deterministic_facts':facts,'requested_fields':fields},ensure_ascii=False)}],max_tokens=1000)
        if reply['finish_reason']=='length':raise ValueError('OUTPUT_TRUNCATED')
        answer=json.loads(reply['message']['content']);row['answer']=answer
        row['passed']=all(answer.get(k)==v for k,v in expected.items());row['status']='COMPLETED'
    except (RuntimeError,ValueError,KeyError) as exc:row.update({'status':'UNFINISHED','error':str(exc)[:200],'passed':False})
    write_json(path,row);answers.append(row)
    print(json.dumps({'role':role,'status':row['status'],'passed':row['passed']},ensure_ascii=False),flush=True)
write_json(OUT/'review_repairs/summary.json',answers)
write_json(OUT/'budget_summary.json',budget_snapshot())
