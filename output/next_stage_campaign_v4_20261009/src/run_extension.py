"""Budget-matched logical stages; retain failures, no semantic gold claims."""
import argparse, copy, hashlib, json, time, threading
from concurrent.futures import ThreadPoolExecutor
from pilot_runtime import BASE, OUT, POLICY, Client, write_json, budget_snapshot
from agent_tools import context, TOOLS, dispatch, validate_instance
from legacy_methods import SCHEMA, REVIEW, PATCH, rule_extract, apply_patches, compare_revision, compact_feedback

FOCI={
 'semantics':'Audit damage versus forecast, precautionary closure, reopening and aggregate counts; bind relative dates to T0. Proposed mandatory tasks require explicit damage or pending inspection. Check exact source quotes. Do not treat all prevention tasks as damage.',
 'geography':'Audit named-place identity, duplicate records, region versus point geometry, and shared idealized-site separation. Coordinates with unverified geometry remain null; retain unresolved task records. Real site eligibility is unknown but study-site eligibility is assumed.',
 'history':'Audit the wind manifest: strict earlier-storm training, target exclusion, units, positive normalized probabilities, hashes, conditional domain. Target-future data are isolated for offline evaluation. Retrospective reanalysis is not an as-issued forecast.',
}

class Quota:
    def __init__(self):self.lock=threading.Lock();self.calls=0;self.tokens=0;self.tools=0
    def reserve(self,allowance):
        with self.lock:
            if self.calls>=5:raise RuntimeError('CALL_LIMIT')
            if self.tokens+allowance>POLICY['maximum_method_tokens']:raise RuntimeError('TOKEN_RESERVATION_LIMIT')
            self.calls+=1;self.tokens+=allowance
    def settle(self,reserved,actual):
        with self.lock:self.tokens+=actual-reserved
    def tool(self):
        with self.lock:
            self.tools+=1
            if self.tools>15:raise RuntimeError('TOOL_LIMIT')

class Session:
    def __init__(self,event,arm,started,quota=None):
        self.event=event;self.arm=arm;self.deadline=started+POLICY['maximum_method_wall_seconds'];self.client=Client()
        self.calls=0;self.tokens=0;self.tool_calls=0;self.trace=[];self.quota=quota or Quota()

    def generate(self,name,system,task,history=None,maximum=16384):
        messages=copy.deepcopy(history) if history else [{'role':'system','content':system}]
        if history:messages[0]={'role':'system','content':system}
        messages.append({'role':'user','content':json.dumps(task,ensure_ascii=False,separators=(',',':'))})
        for i in range(2):
            # Reserve the input and maximum completion before dispatch: no final-call token overshoot.
            allowance=len(json.dumps({'messages':messages,'tools':TOOLS},ensure_ascii=False).encode())+4096+maximum
            if time.monotonic()>=self.deadline:raise RuntimeError('METHOD_DEADLINE')
            self.quota.reserve(allowance)
            reply=self.client.complete(f'ext1_{self.event}_{self.arm}_{name}_{i}',messages,tools=None,max_tokens=maximum,deadline=self.deadline)
            self.quota.settle(allowance,reply['usage']['total_tokens'])
            self.calls+=1;self.tokens+=reply['usage']['total_tokens']
            self.trace.append({'stage':name,'reply':reply})
            if reply['finish_reason']=='length':raise RuntimeError('OUTPUT_TRUNCATED')
            message=reply['message'];messages.append(message)
            if message.get('tool_calls'):
                for call in message['tool_calls']:
                    self.tool_calls+=1
                    self.quota.tool()
                    args=json.loads(call['function']['arguments']);value=dispatch(call['function']['name'],args,self.event)
                    self.trace.append({'stage':name,'tool':call['function']['name'],'arguments':args,'result':value})
                    messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(value,ensure_ascii=False)})
                continue
            result=json.loads(message.get('content') or '')
            if not isinstance(result,dict):raise ValueError('Expected JSON object')
            return result,messages
        raise RuntimeError('STAGE_TURN_LIMIT')

def run(event,arm):
    folder=OUT/'runs'/f'{event}_{arm}';path=folder/'result.json'
    if path.exists():return json.loads(path.read_text())
    started=time.monotonic();session=None;shared=context(event)
    result={'event_id':event,'method':arm,'phase':'development_only','repetition':1,'human_reference_available':False,
        'semantic_accuracy':None,'regret':None,'status':'RUNNING'}
    write_json(folder/'shared_context.json',shared)
    try:
        if arm=='R':proposal=rule_extract(event);final=proposal;reviews=[]
        else:
            session=Session(event,arm,started)
            proposal,history=session.generate('proposal',SCHEMA,{'shared_tools':shared,'task':'Extract all supported place/event records and preserve unresolved aggregate/area incidents.'})
            write_json(folder/'proposal.json',proposal)
            feedback=compact_feedback(proposal,event);write_json(folder/'deterministic_feedback.json',feedback)
            reviews=[]
            if arm=='S':
                for focus,prompt in FOCI.items():
                    review,history=session.generate('review_'+focus,SCHEMA,{'instruction':REVIEW,'focus':prompt,'proposal':proposal,'checks':feedback},history=history,maximum=1600)
                    reviews.append({'role':'same_agent_'+focus,'review':review})
                patch,history=session.generate('revision',SCHEMA,{'instruction':PATCH,'task':'Revise original proposal using all previous self-checks and deterministic checks.'},history=history)
            else:
                def audit(focus):
                    child=Session(event,arm,started,session.quota)
                    review,_=child.generate('review_'+focus,REVIEW,{'focus':FOCI[focus],'proposal':proposal,'shared_tools':shared,'checks':feedback},maximum=1600)
                    return focus,review,child
                with ThreadPoolExecutor(max_workers=3) as pool:
                    for focus,review,child in pool.map(audit,FOCI):
                        session.calls+=child.calls;session.tokens+=child.tokens;session.tool_calls+=child.tool_calls;session.trace.extend(child.trace)
                        reviews.append({'role':focus,'review':review})
                # Each review reserved from independent stage quota; aggregate still checked before revision.
                patch,_=session.generate('revision',PATCH,{'proposal':proposal,'shared_tools':shared,'reviews':reviews,'checks':feedback})
            final=apply_patches(proposal,patch);write_json(folder/'patch.json',patch)
        check=validate_instance(final,event);write_json(folder/'final_proposal.json',final)
        write_json(folder/'reviews.json',reviews)
        result.update(status='COMPLETED',validation=check,revision=compare_revision(proposal,final),
            calls=session.calls if session else 0,tokens=session.tokens if session else 0,tool_calls=session.tool_calls if session else 0,
            nominal_logical_stages=5 if session else 0)
    except Exception as exc:
        result.update(status='FAILED',error=type(exc).__name__+': '+str(exc)[:180],calls=session.calls if session else 0,tokens=session.tokens if session else 0)
    result['wall_seconds']=time.monotonic()-started
    result['context_sha256']=hashlib.sha256((folder/'shared_context.json').read_bytes()).hexdigest()
    result['api_budget']=budget_snapshot();write_json(folder/'trace.json',session.trace if session else [])
    write_json(path,result);print(json.dumps({k:result.get(k) for k in ['event_id','method','status','calls','tokens','wall_seconds','error']},ensure_ascii=False),flush=True)
    return result

def ablation(event='EXT_RAGASA_2025'):
    src=OUT/'runs'/f'{event}_M';folder=OUT/'runs'/f'{event}_M_no_feedback'
    if (folder/'result.json').exists():return
    prior=json.loads((src/'result.json').read_text())
    if prior['status']!='COMPLETED':return
    proposal=json.loads((src/'proposal.json').read_text());shared=json.loads((src/'shared_context.json').read_text())
    start=time.monotonic();s=Session(event,'M_no_feedback',start)
    result={'event_id':event,'method':'M_no_feedback','phase':'paired_counterfactual_development','human_reference_available':False,'semantic_accuracy':None,'regret':None,
            'reused_proposal_and_reviews':str(src.relative_to(BASE)),'allocated_logical_stages':5,'status':'RUNNING'}
    try:
        patch,_=s.generate('revision',PATCH,{'proposal':proposal,'shared_tools':shared,'checks':compact_feedback(proposal,event),
            'task':'Revise using shared evidence and deterministic checks; no specialized review feedback is provided.'})
        final=apply_patches(proposal,patch);write_json(folder/'patch.json',patch);write_json(folder/'final_proposal.json',final)
        result.update(status='COMPLETED',validation=validate_instance(final,event),revision=compare_revision(proposal,final),
            inherited_calls=prior['calls']-sum(t['reply']['call_id'].find('_revision_')>=0 for t in json.loads((src/'trace.json').read_text()) if 'reply' in t),
            incremental_calls=s.calls,incremental_tokens=s.tokens,incremental_wall_seconds=time.monotonic()-start)
    except Exception as exc:result.update(status='FAILED',error=type(exc).__name__+': '+str(exc)[:180])
    result['api_budget']=budget_snapshot();write_json(folder/'trace.json',s.trace);write_json(folder/'result.json',result)

def freeze():
    paths=[p for name in ['src','configs','data'] for p in (BASE/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    manifest={str(p.relative_to(BASE)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    f=BASE/'frozen_protocol.json'
    if f.exists():
        if json.loads(f.read_text())!=manifest:raise RuntimeError('Protocol/input changed after freeze')
    else:write_json(f,manifest)

def main():
    freeze()
    for i,event in enumerate(POLICY['events']):
        run(event,'R')
        for arm in (['S','M'] if i%2==0 else ['M','S']):run(event,arm)
    ablation()
    print(json.dumps(budget_snapshot()),flush=True)

if __name__=='__main__':main()
