"""Concurrent HTTP client, atomic reservations, conservative cumulative accounting."""
from pathlib import Path
from contextlib import contextmanager
import datetime as dt
import fcntl,hashlib,json,ssl,time,urllib.request,re
import certifi
BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[1]
POLICY=json.loads((BASE/'configs/development_protocol.json').read_text())
OUT=BASE/'results/campaign';OUT.mkdir(parents=True,exist_ok=True)
LEDGER=OUT/'api_ledger.jsonl'
def write_json(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp')
 tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n');tmp.replace(path)
@contextmanager
def ledger_lock():
 with (OUT/'.budget.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  try:yield
  finally:fcntl.flock(lock,fcntl.LOCK_UN)
def read_rows(path):return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
def priced_usage(usage):
 return (usage['prompt_tokens']*POLICY['input_price_ceiling_cny_per_million']+usage['completion_tokens']*POLICY['output_price_ceiling_cny_per_million'])/1e6
def snapshot_unlocked():
 rows=read_rows(LEDGER);responses={r['call_id']:r for r in rows if r['event']=='response'};reserves={r['call_id']:r for r in rows if r['event']=='reserve'}
 if len(reserves)!=sum(r['event']=='reserve' for r in rows):raise RuntimeError('DUPLICATE_LEDGER_RESERVATION')
 used=sum(priced_usage(responses[k]['usage']) if k in responses else r['reserved_cny'] for k,r in reserves.items())
 return {'conservative_accounted_cny':POLICY['prior_conservative_accounted_cny']+used,'stage_accounted_cny':used,
  'authorized_limit_cny':POLICY['global_authorized_budget_cny'],'new_requests':len(reserves),'new_tokens':sum(r['usage']['total_tokens'] for r in responses.values()),
  'pending_or_unknown_billed_calls':len(set(reserves)-set(responses)),'provider_invoice_cost_cny':None}
def budget_snapshot():
 with ledger_lock():return snapshot_unlocked()
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise RuntimeError('Credential redirect refused')
class Client:
 def __init__(self):
  vals={}
  for line in (ROOT/'.local/secrets/deepseek.env').read_text().splitlines():
   if line.strip() and not line.lstrip().startswith('#') and '=' in line:
    k,v=line.split('=',1);vals[k.strip()]=v.strip().strip('"\'')
  self.key=vals.get('DEEPSEEK_API_KEY','')
  if not self.key or vals.get('DEEPSEEK_BASE_URL','').rstrip('/')!='https://api.deepseek.com':raise ValueError('Missing key or unexpected endpoint')
  if vals.get('DEEPSEEK_MODEL')!=POLICY['model']:raise ValueError('Model differs from protocol')
  self.opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
 def scrub(self,obj):return json.loads(json.dumps(obj,ensure_ascii=False).replace(self.key,'[REDACTED]'))
 def log_unlocked(self,row):
  row=dict(row,time_utc=dt.datetime.now(dt.timezone.utc).isoformat())
  with LEDGER.open('a') as f:f.write(json.dumps(self.scrub(row),ensure_ascii=False)+'\n');f.flush()
 def complete(self,call_id,messages,tools=None,max_tokens=2200,deadline=None):
  if not call_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in call_id):raise ValueError('Unsafe call ID')
  cache=OUT/'calls'/(call_id+'.json')
  payload={'model':POLICY['model'],'thinking':{'type':POLICY['thinking']},'temperature':POLICY['temperature'],'messages':messages,'max_tokens':max_tokens,'stream':False}
  if tools:payload.update(tools=tools,tool_choice='auto')
  else:payload['response_format']={'type':'json_object'}
  body=json.dumps(payload,ensure_ascii=False).encode();rh=hashlib.sha256(body).hexdigest()
  reserve=((len(body)+4096)*POLICY['input_price_ceiling_cny_per_million']+max_tokens*POLICY['output_price_ceiling_cny_per_million'])/1e6
  with ledger_lock():
   if cache.exists():
    result=json.loads(cache.read_text())
    if result['request_sha256']!=rh:raise RuntimeError('CACHE_REQUEST_MISMATCH')
    return result
   if any(r.get('call_id')==call_id for r in read_rows(LEDGER)):raise RuntimeError('CALL_ALREADY_RESERVED')
   snap=snapshot_unlocked()
   if snap['new_requests']>=POLICY['maximum_new_generation_requests']:raise RuntimeError('REQUEST_LIMIT')
   if snap['conservative_accounted_cny']+reserve>POLICY['global_authorized_budget_cny'] or snap['stage_accounted_cny']+reserve>POLICY['stage_budget_cny']:raise RuntimeError('BUDGET_LIMIT')
   group=re.match(r'(.+_r\d+)_',call_id)
   if group:
    prefix=group[1]+'_';entries=read_rows(LEDGER);replies={r['call_id']:r for r in entries if r['event']=='response'}
    method_used=sum(priced_usage(replies[r['call_id']]['usage']) if r['call_id'] in replies else r['reserved_cny'] for r in entries if r['event']=='reserve' and r['call_id'].startswith(prefix))
    if method_used+reserve>POLICY['maximum_method_accounted_cny']:raise RuntimeError('METHOD_COST_LIMIT')
   if deadline is not None and deadline-time.monotonic()<1:raise RuntimeError('DEADLINE')
   self.log_unlocked({'event':'reserve','call_id':call_id,'reserved_cny':reserve,'request_sha256':rh,'request':payload,'reservation_monotonic':time.monotonic()})
  # HTTP outside the lock: unfinished reservations already count against both caps.
  started=time.monotonic()
  try:
   remaining=deadline-started if deadline is not None else POLICY['request_timeout_seconds']
   if remaining<1:raise TimeoutError('Deadline before HTTP dispatch')
   request=urllib.request.Request('https://api.deepseek.com/chat/completions',data=body,headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
   with self.opener.open(request,timeout=min(POLICY['request_timeout_seconds'],remaining)) as response:data=json.loads(response.read())
   finished=time.monotonic();usage=data['usage'];choice=data['choices'][0]
   for key in ['prompt_tokens','completion_tokens','total_tokens']:
    if not isinstance(usage.get(key),int) or usage[key]<0:raise ValueError('Invalid usage accounting')
   result=self.scrub({'call_id':call_id,'request_sha256':rh,'message':{k:v for k,v in choice['message'].items() if k!='reasoning_content'},'usage':usage,'model':data.get('model'),
    'response_id':data.get('id'),'finish_reason':choice['finish_reason'],'latency_seconds':finished-started,'dispatch_monotonic':started,'finished_monotonic':finished,'usage_allowance_cny':priced_usage(usage)})
   with ledger_lock():
    self.log_unlocked({'event':'response',**result});write_json(cache,result);snap=snapshot_unlocked()
   print(json.dumps({'call':call_id,'tokens':usage['total_tokens'],'finish':result['finish_reason'],'budget':round(snap['conservative_accounted_cny'],6)}),flush=True)
   return result
  except Exception as exc:
   message=self.scrub(str(exc))[:200]
   with ledger_lock():self.log_unlocked({'event':'error','call_id':call_id,'type':type(exc).__name__,'message':message,'dispatch_monotonic':started,'finished_monotonic':time.monotonic()})
   raise RuntimeError(message) from None
