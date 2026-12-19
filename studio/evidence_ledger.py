"""Public, inspectable reasons for each archived decision. Does not invoke an LLM."""
import json
from pathlib import Path
import engine,geo_policy
def explain(rows,decisions,audit):
    out={}
    for r in rows:
        key=r['id'];d=decisions[key];s=d['state']
        loc=[f for f in audit['findings'] if f['evidence']==key]
        links=[dict(id='T'+str(i+1),rule=t['rule'],name=t['name'],xy=t['xy'],merged=len(t['evidence']))
               for i,t in enumerate(audit['tasks']) if key in t['evidence']]
        if links:reason='原句支持已发生水浸，地理匹配通过，按坐标去重'
        elif s=='review':reason='未通过状态、地名一致性或原文格式检查，待复核'
        elif s=='A':reason='；'.join(f['reason'] for f in loc if f['reason']) or '无可用地理位置'
        else:reason={'P':'防备信息','R':'退水或恢复','F':'预报','U':'语义不明确','N':'否认发生'}[s]+'，本句未触发实况巡检规则'
        out[key]=dict(reason=reason,targets=links,match=r['match'],status=s,
                      pending=[v['reason'] for v in loc if v['reason']])
    return out
if __name__=='__main__':
    data=[]
    for key,e in engine.events.items():
        rows=engine.retrieve(e);audit=geo_policy.compile_event(e)
        d=geo_policy.labels();ex=explain(rows,d,audit)
        for r in rows:
            assert r['published']<=e['T0']
            data.append(dict(event=key,cutoff=e['T0'],source=r,decision=d[r['id']],audit=ex[r['id']]))
    assert len(data)==1402
    Path(__file__).with_name('evidence_ledger.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data))
