"""Conservative retrospective flood inspection policy, not live dispatch."""
from collections import defaultdict
import json, re, hashlib
from pathlib import Path
from functools import lru_cache
from engine import events, retrieve

DIR=Path(__file__).resolve().parent/'macau'
META=json.loads((DIR/'source.json').read_text())
@lru_cache
def index():
    raw=(DIR/'gazetteer.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=META['gazetteer_sha256']:
        raise ValueError('Geography checksum mismatch')
    return json.loads(raw)

@lru_cache
def lookup():
    names=defaultdict(list)
    for g in index():
        if g['kind']=='road' or g['name'] in ('內港北雨水泵站','內港南雨水泵房'):
            for a in g['aliases']:
                if len(a)>=3 and re.search('[一-龥]',a):
                    names[a].append(g)
    for a,b in [('十月初五街','十月初五日街'),('孫逸仙圓形地','孫逸仙博士圓形地')]:
        names[a]=names[b]
    return names, re.compile('|'.join(map(re.escape,sorted(names,key=len,reverse=True))))

def local(g):
    return [round((g['lon']-113.53)*103083,3),round((g['lat']-22.18)*111320,3)]

def classify(record):
    s=record['quote']
    aliases,pattern=lookup()
    findings=[]
    def add(name,g,rule,why):
        status='review' if why else 'proxy'
        findings.append(dict(evidence=record['id'],mention=name,rule=rule,status=status,reason=why,feature=g))
    for hit in re.finditer(r'(?:已|曾|亦|開始|开始|已經|已经)*(?:出現|出现|發生|发生)(?:嚴重|严重|輕微|轻微|大面積|大面积)?水浸',s):
        pre=s[:hit.start()].rstrip('，, ')
        clause=re.split('[，,：:﹕]',pre)[-1]
        if not clause or re.search('會因|会因|至明日|至凌晨|以南|以北|预计|或將|將於',clause):continue
        if re.search('過去|过去|月前|去年|上次|未來|未来|機會|机会|可能|一旦|預[測料計]|预[测料计]|將|将|容易|尚未|未有|沒有|没有|不會|不会|若|假如|演習|演习|恐|或會|有機|一般|(?:會|会|未|當|当)$',pre[-50:]):continue
        if not (re.search('曾出現|曾出现|現時|现时|目前|今早|已出現|已出现|開始出現|开始出现|受到|受颱風|受台风|受超強|受強颱',pre[-90:]+hit.group()) or re.search('水深|民政總署正動員',s[hit.end():])):continue
        reason='仅日期与主题关联' if record['match']=='date_topic_only' else ''
        # Take the street before a bounded segment. Landmarks after 由 are not targets.
        roadtext=clause.split('由')[0] if '至' in clause and '由' in clause else clause
        found=list(pattern.finditer(roadtext))
        for m in found:
            a=m.group(); gs=aliases[a]
            why=reason or ('同名或跨区范围待核' if len(gs)!=1 or gs[0]['radius_m']>2000 else '')
            add(a,gs[0] if len(gs)==1 else None,'street_vertex',why)
        if re.search('內港|内港',clause) and (not found or '內港、' in clause):
            south='內港南' in clause or '内港南' in clause
            for site in (['內港南雨水泵房'] if south else ['內港北雨水泵站','內港南雨水泵房']):
                add(re.search('[內内]港南?',clause).group(),aliases[site][0],'area_sentinel',reason)
        elif not found:
            add(clause[-32:],None,'unresolved','无唯一地理依据')
    return findings

def compile_event(e):
    rows=retrieve(e)
    hits=[]; by_name={}
    records=[]
    for r in rows:
        found=classify(r)
        if not found:continue
        hits.extend(found)
        records.append(dict(r,state='曾水浸 · 已回落' if re.search('回落至正常|已退水',r['quote']) else '水浸记录待核',reason=' / '.join(sorted({f['reason'] or f['rule'] for f in found})),
                            place='、'.join(dict.fromkeys(f['mention'] for f in found)),
                            verdict='条件仿真' if any(f['status']=='proxy' for f in found) else '待核',
                            location=None))
        for h in found:
            if h['status']!='proxy':continue
            g=h['feature']
            t=by_name.setdefault(g['name'],dict(name=g['name'],xy=local(g),feature=g,rule=h['rule'],evidence=[]))
            if r['id'] not in t['evidence']:t['evidence'].append(r['id'])
    tasks=[by_name[k] for k in sorted(by_name)]
    return dict(event=e['event_id'],cutoff=e['T0'],policy='retrospective-flood-v1',geo=META,
                scanned=len(rows),records=records,findings=hits,tasks=tasks,
                unselected_ids=[r['id'] for r in rows if not any(x['id']==r['id'] for x in records)])

if __name__=='__main__':
    for e in events.values():
        d=compile_event(e)
        if d['records']:
            print(e['event_id'],[(r['id'],r['place'],r['reason']) for r in d['records']])
