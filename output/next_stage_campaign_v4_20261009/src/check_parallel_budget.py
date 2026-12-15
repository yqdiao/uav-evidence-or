"""Mock HTTP verifies real concurrency and financial invariants, without API calls."""
import json,tempfile,threading,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pilot_runtime as rt

def main():
 original=(rt.OUT,rt.LEDGER,dict(rt.POLICY));proof={}
 with tempfile.TemporaryDirectory() as temp:
  rt.OUT=Path(temp);rt.LEDGER=rt.OUT/'ledger.jsonl'
  rt.POLICY.update(prior_conservative_accounted_cny=0,global_authorized_budget_cny=10,maximum_new_generation_requests=20)
  msg=[{'role':'user','content':'Return JSON {}'}];mt=10
  payload={'model':rt.POLICY['model'],'thinking':{'type':rt.POLICY['thinking']},'temperature':rt.POLICY['temperature'],'messages':msg,'max_tokens':mt,'stream':False,'response_format':{'type':'json_object'}}
  reserve=((len(json.dumps(payload,ensure_ascii=False).encode())+4096)*2+mt*8)/1e6
  rt.POLICY['stage_budget_cny']=3*reserve+1e-8
  gate=threading.Event();ready=threading.Event();lock=threading.Lock();active=0;peak=0
  class Reply:
   def __enter__(self):return self
   def __exit__(self,*a):return False
   def read(self):return json.dumps({'usage':{'prompt_tokens':5,'completion_tokens':1,'total_tokens':6},'choices':[{'message':{'role':'assistant','content':'{}'},'finish_reason':'stop'}]}).encode()
  class Mock:
   def open(self,request,timeout):
    nonlocal active,peak
    with lock:
     active+=1;peak=max(peak,active)
     if active==3:ready.set()
    if not gate.wait(5):raise TimeoutError('Concurrent dispatch did not occur')
    with lock:active-=1
    return Reply()
  c=object.__new__(rt.Client);c.key='MOCK_SECRET_NEVER_LOG';c.opener=Mock()
  with ThreadPoolExecutor(max_workers=3) as pool:
   futures=[pool.submit(c.complete,f'mock_{i}',msg,max_tokens=mt) for i in range(3)]
   assert ready.wait(4),'NETWORK_LOCK_STILL_SERIAL'
   pending=rt.budget_snapshot();assert pending['new_requests']==3 and abs(pending['stage_accounted_cny']-3*reserve)<1e-10
   try:c.complete('fourth',msg,max_tokens=mt);raise AssertionError('BUDGET_OVERRUN')
   except RuntimeError as e:assert str(e)=='BUDGET_LIMIT'
   try:c.complete('mock_0',msg,max_tokens=mt);raise AssertionError('DUPLICATE_DISPATCH')
   except RuntimeError as e:assert str(e)=='CALL_ALREADY_RESERVED'
   gate.set();results=[f.result() for f in futures]
  settled=rt.budget_snapshot();assert settled['new_requests']==3 and settled['new_tokens']==18 and abs(settled['stage_accounted_cny']-3*18/1e6)<1e-10
  cached=c.complete('mock_0',msg,max_tokens=mt);assert cached==results[0] and rt.budget_snapshot()==settled
  class Fail:
   def open(self,*a,**k):raise OSError('MOCK_SECRET_NEVER_LOG test failure')
  c.opener=Fail()
  try:c.complete('failed',msg,max_tokens=mt);raise AssertionError('FAILURE_EXPECTED')
  except RuntimeError as e:assert 'MOCK_SECRET_NEVER_LOG' not in str(e)
  failed=rt.budget_snapshot();assert failed['pending_or_unknown_billed_calls']==1 and abs(failed['stage_accounted_cny']-settled['stage_accounted_cny']-reserve)<1e-10
  assert 'MOCK_SECRET_NEVER_LOG' not in rt.LEDGER.read_text()
  proof={'status':'PASS','mock_network_peak_concurrency':peak,'pending_reservations_counted':True,'fourth_dispatch_over_cap_rejected':True,'duplicate_call_rejected':True,'cache_not_rebilled':True,'failed_call_conservatively_reserved':True,'credential_redaction_checked':True,'paid_api_requests':0}
 rt.OUT,rt.LEDGER,rt.POLICY=original
 rt.write_json(rt.BASE/'results/parallel_budget_check.json',proof);print(json.dumps(proof))
if __name__=='__main__':main()
