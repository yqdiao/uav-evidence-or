"""Controlled development checks for the new shared instance-data gate."""
import copy
import json
from agent_tools import validate_instance
from run_development import rule_extract
from pilot_runtime import BASE, write_json

event='DEV_SAOLA_2023'
base=rule_extract(event)
cases=[('valid_but_incomplete',{},None),
       ('unsupported_quote',{'evidence':'This deliberately fabricated sentence does not exist in the source.'},'NO_EXACT_EVIDENCE'),
       ('wrong_document',{'source_id':'NONEXISTENT'},'NO_EXACT_EVIDENCE'),
       ('invented_coordinates',{'latitude':22.16,'longitude':113.565},'UNVERIFIED_GEOMETRY_ADMITTED'),
       ('invented_site_permission',{'site_eligibility':'yes'},'UNVERIFIED_SITE_ADMITTED'),
       ('forecast_mandatory',{'event_status':'forecast','task_candidate':True},'TASK_POLICY_VIOLATION'),
       ('unknown_event_status',{'event_status':'invented_state'},'INVALID_STATUS'),
       ('string_boolean',{'task_candidate':'false'},'INVALID_TASK_FLAG')]
results=[]
for name,patch,expected in cases:
    item=copy.deepcopy(base);item['records'][0].update(patch)
    checked=validate_instance(item,event)
    errors={e for r in checked['rejected'] for e in r['errors']}
    passed=not errors if expected is None else expected in errors
    results.append({'fixture':name,'expected_rejection':expected,'actual_rejections':sorted(errors),'passed':passed,
                    'or_dispatch':checked['or_dispatch'],'scope':'controlled data-gate fixture; not a measured real Agent error rate'})
    assert passed,name
write_json(BASE/'results/development_gate_checks.json',results)
print(json.dumps({'fixtures':len(results),'passed':sum(r['passed'] for r in results),'geometric_reachability_tested':False},ensure_ascii=False))
