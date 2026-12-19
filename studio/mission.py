"""Evidence-to-route lab. Public corpus only, default offline. No user-supplied prompt."""
from pathlib import Path
import json, time, fcntl
from contextlib import contextmanager
import engine, geo_policy, diagnose

CACHE=Path(__file__).resolve().parent/'runs/map_flash'
CAP=500000  # separate cumulative micro-CNY estimate for this map
PAGE=6

class Invalid(ValueError): pass

@contextmanager
def locked():
    CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (CACHE/'.lock').open('a') as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise Invalid('另一个地图进程正在处理诊断')
        yield

def prepare(a):
    e=engine.events.get(a.get('event'))
    mode=a.get('mode','archive')
    n=a.get('n',6)
    page=a.get('page',0)
    if not e or mode not in ('archive','S','M') or n not in (3,6,12,30) or type(n)!=int or type(page)!=int:
        raise Invalid('请核对事件、模式和情景数')
    allrows=engine.retrieve(e)
    pages=max(1,(len(allrows)+PAGE-1)//PAGE) if mode!='archive' else 1
    if not 0<=page<pages:raise Invalid('请重新选择批次')
    rows=allrows if mode=='archive' else allrows[page*PAGE:(page+1)*PAGE]
    strings=list(dict.fromkeys(r['quote'] for r in rows))
    jobs=[];reserve=0;blocked=''
    if strings and mode!='archive':
        key,model=engine.config()
        for role in range(1 if mode=='S' else 2):
            payload=diagnose.payload_for(strings,role)
            code=engine.digest(payload)
            path=CACHE/(code+'.json')
            if path.exists():
                if 'content' not in json.loads(path.read_bytes()):blocked='上次请求未结算，请先核对账单，系统不会自动重试'
            else:
                reserve+=(len(payload)+512)*2+1200*8
            jobs.append(dict(role=role,hash=code,cached=path.exists(),request=json.loads(payload)))
        if reserve and (not key or model!='deepseek-flash'):blocked='请在本机配置 DeepSeek Flash 密钥与模型'
        if max(map(len,strings))>420:blocked='有超长片段，请使用归档结果'
    used=sum(json.loads(p.read_bytes())['charge'] for p in CACHE.glob('*.json'))
    if reserve+used>CAP and reserve:blocked='地图试验累计预算不足，请使用归档结果'
    sig=engine.digest(json.dumps([e,rows,jobs,n,mode,page,reserve],sort_keys=True).encode())
    return dict(event=e,mode=mode,n=n,page=page,pages=pages,total=len(allrows),rows=rows,jobs=jobs,
                cap=CAP,spent=used,reserve=reserve,blocked=blocked,signature=sig)

def preview(a):
    # Coverage metadata is for the operator only. Never pass it into the solver or LLM.
    p=prepare(a)
    event=p['event']
    docs=[{k:d[k] for k in ('title','published','url','screen','doc_id','text_sha256')}
          for d in engine.docs if d['event_id']==event['event_id'] and d['canonical_id']==d['doc_id']]
    before=sum(d['screen']=='pre_T0_candidate' for d in docs)
    stats,winds=engine.scenarios(event,p['n'],42)
    target_hours=sum(r['catalog_event_id']==event['event_id'] for r in engine.wind)
    reason=('本地归档尚未关联该事件的官方通报，无法提取地点。' if not docs else
            '有归档通报，但没有符合截止前 96 小时准入规则的原文。' if not before else
            '准入通报未匹配水浸、積水、积水、淹沒或淹没。' if not p['total'] else '')
    p['coverage']=dict(documents=docs,eligible=before,target_hours=target_hours,
                       training=stats,winds=winds,reason=reason)
    return p

def diagnose_rows(a):
    with locked():
        p=prepare(a)
        if p['signature']!=a.get('signature'):raise Invalid('资料或缓存发生变化，请重新预览')
        if p['blocked']:raise Invalid(p['blocked'])
        if p['reserve'] and a.get('paid') is not True:raise Invalid('尚未确认本次付费')
        rows=p['rows']
        if p['mode']=='archive':return p,{r['id']:geo_policy.labels()[r['id']] for r in rows}
        strings=list(dict.fromkeys(r['quote'] for r in rows))
        labels=[]
        for job in p['jobs']:
            o=diagnose.ask(strings,job['role'],bool(p['reserve']),CACHE,CAP)
            job.update({k:v for k,v in o.items() if k!='content'})
            labels.append(diagnose.parse(o,strings))
        out={}
        for r in rows:
            q=r['quote']
            vals=[d.get(q) for d in labels]
            ok=all(v and len(v[1])<=4 and 2<=len(v[2])<=16 and v[:2]==vals[0][:2] for v in vals)
            out[r['id']]=dict(id=r['id'],event=p['event']['event_id'],hash=engine.digest(q.encode()),
                              first=vals[0],second=vals[1] if len(vals)==2 else None,
                              state=vals[0][0] if ok else 'review')
        return p,out

def run(a):
    start=time.monotonic()
    p,d=diagnose_rows(a)
    e=p['event']
    audit=geo_policy.compile_event(e,p['rows'],d)
    if p['mode']=='S':
        audit['policy']='single-evidence'
        for rec in audit['records']:rec['state']='单角色实况'
    tasks=audit['tasks']
    stats,winds=engine.scenarios(e,p['n'],42)
    from evidence_ledger import explain
    p.update(explanation=explain(p['rows'],d,audit),decisions=d,audit=audit,training=stats,winds=winds,
             estimate=sum(j['charge'] for j in p['jobs'] if not j['cached']),
             provenance='historical conditional simulation; proxy locations; no human labels')
    p['evidence_hash']=engine.digest(json.dumps([e,p['rows'],p['mode'],d],sort_keys=True).encode())
    if not p['rows']:p['reason']='截止时点前未匹配到通报片段。'
    elif not tasks:p['reason']=('实况地点未能可靠定位。' if audit['records'] else '没有通过本模式核验的实况记录。')+'不能据此判断当地没有灾情。'
    elif len(tasks)>8:p['reason']='超过在线精确求解的 8 个目标上限，保留全部证据供批处理。'
    elif not winds:p['reason']='截止前没有可用的训练风。'
    else:solve(p)
    p['elapsed']=time.monotonic()-start
    return p

def solve(p):
    import large_lbbd, parallel_fleet as pf
    from mixed_master import Master
    from map_archive import policy
    e=p['event'];tasks=p['audit']['tasks'];winds=p['winds']
    c=pf.instance(42,10)
    c.update(n=len(tasks),pts=[t['xy'] for t in tasks],winds=winds,event=e['event_id'],
             cutoff=e['T0'],evidence_hash=p['evidence_hash'])
    x=large_lbbd.solve_fleet(c,workers=3,mode='exact',polish=0,full=True)
    m=Master(c['kinds'],c['capacity'],[w['p'] for w in winds])
    trace=[];plans={}
    for b in x['batches']:
        i=b[0]['i']
        m.apply(i,b)
        if i in m.upper:
            for row in b:plans[i,row['o']]=row['plan']
        pair=[]
        for lam in (0.,.5):
            m.risk=(.9,lam,0.)
            pair.append(m.optimize())
        trace.append(dict(assignment=m.homes[i],excluded=i in m.excluded,bounds=pair))
    p.update(instance=c,trace=trace,seconds=x['seconds'],status=x['status'],workers=3,
             alpha=.9,sha=x['sha'],subproblems=x['batches'],homes=m.homes)
    if not m.upper:
        p['reason']='没有可覆盖全部训练情景的驻机方案。'
        p['unreachable']=[]
        for o,w in enumerate(winds):
            tables=[pf.mix.matrix(c['pts'],c['bases'],w,k) for k in sorted(set(c['kinds']))]
            for i,t in enumerate(tasks):
                checks=[dict(minimum=float(min(T[i,c['n']:]+T[c['n']:,i])),limit=limit)
                        for T,limit in tables]
                if all(v['minimum']>v['limit']+1e-7 for v in checks):
                    p['unreachable'].append(dict(wind=o+1,target=t['name'],types=checks))
        return
    ps=[policy(m,plans,c,lam) for lam in (0.,.5)]
    if any(abs(ps[1][k]-x['result'][k])>1e-7 for k in ('ub','lb')):raise ArithmeticError('replay')
    nodes=[dict(names=[t['name']],id='T'+str(i+1),lon=t['feature']['lon'],lat=t['feature']['lat'],
                evidence=t['evidence'],rule=t['rule']) for i,t in enumerate(tasks)]
    p['case']=dict(seed=42,n=len(tasks),nodes=nodes,policies=ps,sha=x['sha'])

if __name__=='__main__':
    import sys
    a=dict(event='2017-08',mode='M' if '--paid' in sys.argv else 'archive',n=6)
    pre=prepare(a)
    if pre['reserve']>50000:raise Invalid('test limit')
    print('reservation',pre['reserve'],flush=True)
    p=run(dict(a,signature=pre['signature'],paid='--paid' in sys.argv))
    print([(j['model'],j['input'],j['output'],j['cached']) for j in p['jobs']],p['estimate'])
    print(p.get('reason'),p.get('status'),p['decisions'],len(json.dumps(p,allow_nan=False)))
