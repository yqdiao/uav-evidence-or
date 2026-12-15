"""Shared, credential-safe client and cumulative conservative budget ledger."""
from pathlib import Path
import datetime as dt
import fcntl
import hashlib
import json
import ssl
import time
import urllib.request
import urllib.error
import certifi

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[1]
POLICY=json.loads((BASE/'configs/development_protocol.json').read_text())
OUT=BASE/'results/development_v3'
OUT.mkdir(parents=True,exist_ok=True)
LEDGER=OUT/'api_ledger.jsonl'


def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)


def read_rows(path):return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def budget_snapshot():
    # Preserve paid smoke-test usage, and reservations lacking usage responses.
    old=read_rows(BASE/'results/request_ledger.jsonl')
    old_responses={r['label']:r for r in old if r['event']=='response'}
    used=0
    for row in old:
        if row['event']=='dispatch_reserved':
            reply=old_responses.get(row['label'])
            used+=(priced_usage(reply['usage']) if reply and reply.get('usage') else row['reserved_cny'])
    rows=[]
    for path in sorted((BASE/'results').glob('development*/api_ledger.jsonl')):
        rows.extend(read_rows(path))
    responses={r['call_id']:r for r in rows if r['event']=='response'}
    count=0;tokens=0
    for row in rows:
        if row['event']=='reserve':
            count+=1;reply=responses.get(row['call_id'])
            used+=priced_usage(reply['usage']) if reply else row['reserved_cny']
            if reply:tokens+=reply['usage']['total_tokens']
    return {'conservative_accounted_cny':used,'authorized_limit_cny':POLICY['global_authorized_budget_cny'],
            'new_requests':count,'new_tokens':tokens,'provider_invoice_cost_cny':None}


def priced_usage(usage):
    return (usage['prompt_tokens']*POLICY['input_price_ceiling_cny_per_million']+usage['completion_tokens']*POLICY['output_price_ceiling_cny_per_million'])/1e6


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise RuntimeError('Credential redirect refused.')


class Client:
    def __init__(self):
        vals={}
        for line in (ROOT/'.local/secrets/deepseek.env').read_text().splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                k,v=line.split('=',1);vals[k.strip()]=v.strip().strip('\"\'')
        self.key=vals.get('DEEPSEEK_API_KEY','')
        if not self.key or vals.get('DEEPSEEK_BASE_URL','').rstrip('/')!='https://api.deepseek.com':
            raise ValueError('Missing key or unexpected endpoint.')
        if vals.get('DEEPSEEK_MODEL')!=POLICY['model']:raise ValueError('Model changed since development protocol.')
        self.opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))

    def scrub(self,obj):
        # Replace in serialized strings before storage, including exception text.
        return json.loads(json.dumps(obj,ensure_ascii=False).replace(self.key,'[REDACTED]'))

    def log(self,row):
        row['time_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
        with LEDGER.open('a') as f:f.write(json.dumps(self.scrub(row),ensure_ascii=False)+'\n')

    def complete(self,call_id,messages,tools=None,max_tokens=2200,deadline=None):
        cache=OUT/'calls'/(call_id+'.json')
        if cache.exists():return json.loads(cache.read_text())
        payload={'model':POLICY['model'],'thinking':{'type':POLICY['thinking']},'temperature':POLICY['temperature'],
                 'messages':messages,'max_tokens':max_tokens,'stream':False}
        if tools:payload.update({'tools':tools,'tool_choice':'auto'})
        else:payload['response_format']={'type':'json_object'}
        body=json.dumps(payload,ensure_ascii=False).encode()
        with (OUT/'.budget.lock').open('w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            snapshot=budget_snapshot()
            reserve=((len(body)+4096)*POLICY['input_price_ceiling_cny_per_million']+max_tokens*POLICY['output_price_ceiling_cny_per_million'])/1e6
            if snapshot['new_requests']>=POLICY['maximum_new_generation_requests']:raise RuntimeError('REQUEST_LIMIT')
            if snapshot['conservative_accounted_cny']+reserve>POLICY['global_authorized_budget_cny']:raise RuntimeError('BUDGET_LIMIT')
            remaining=deadline-time.monotonic() if deadline is not None else POLICY['request_timeout_seconds']
            if remaining<1:raise RuntimeError('DEADLINE')
            self.log({'event':'reserve','call_id':call_id,'reserved_cny':reserve,'request_sha256':hashlib.sha256(body).hexdigest(),'request':payload})
            request=urllib.request.Request('https://api.deepseek.com/chat/completions',data=body,
                headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
            started=time.monotonic()
            try:
                with self.opener.open(request,timeout=min(POLICY['request_timeout_seconds'],remaining)) as response:
                    data=json.loads(response.read())
                usage=data['usage'];choice=data['choices'][0]
                if not isinstance(usage.get('total_tokens'),int):raise ValueError('Missing token accounting')
                visible={k:v for k,v in choice['message'].items() if k!='reasoning_content'}
                result={'call_id':call_id,'message':visible,'usage':usage,'model':data.get('model'),'response_id':data.get('id'),
                        'finish_reason':choice['finish_reason'],'latency_seconds':time.monotonic()-started,
                        'usage_allowance_cny':priced_usage(usage)}
                self.log({'event':'response',**result});write_json(cache,self.scrub(result))
                print(json.dumps({'call':call_id,'tokens':usage['total_tokens'],'finish':result['finish_reason'],'budget':round(budget_snapshot()['conservative_accounted_cny'],4)}),flush=True)
                return result
            except (urllib.error.URLError,TimeoutError,OSError,ValueError,KeyError) as exc:
                self.log({'event':'error','call_id':call_id,'type':type(exc).__name__,'message':str(exc)[:200]})
                raise RuntimeError(str(self.scrub(str(exc)))[:200]) from None
