"""Version 2. Evidence-linked, *conditional* targets; never infer city-wide flood coordinates."""
from collections import defaultdict, Counter
from functools import lru_cache
from pathlib import Path
import json, re, math
import compile_tasks as geo
import engine, diagnose

ROOT=Path(__file__).resolve().parent
NETWORK=ROOT/'macau'/'network.json'
@lru_cache
def network():
    x=json.loads(NETWORK.read_bytes())
    if x['source']!=geo.META['sha256']:raise ValueError('OSM version mismatch')
    return x

@lru_cache
def index():
    poi=defaultdict(list)
    for g in geo.index():
        if g['kind']=='poi':
            for a in g['aliases']:poi[a].append(g)
    return poi

def ll(x,y):
    return dict(lon=round(113.53+x/103083,8),lat=round(22.18+y/111320,8))

def snap(name,xy):
    hits=[]
    for g in network()['segments']:
        if g['name']!=name:continue
        line=[geo.local(dict(lon=x,lat=y)) for x,y in g['line']]
        for a,b in zip(line,line[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]
            t=((xy[0]-a[0])*dx+(xy[1]-a[1])*dy)/max(dx*dx+dy*dy,1.e-12)
            t=max(0.,min(1.,t))
            p=(a[0]+dx*t,a[1]+dy*t)
            hits.append((math.dist(xy,p),g['id'],p))
    return min(hits) if hits else None

def segment(name,anchors):
    pts=[geo.local(g) for g in anchors]
    if math.dist(*pts)>120:return None
    a,b=[snap(name,p) for p in pts]
    m=snap(name,[(x+y)/2 for x,y in zip(*pts)])
    if not a or not b or not m or max(a[0],b[0],m[0])>60:return None
    return dict(name=name+' · 路段代理',kind='segment',osm=[m[1]],**ll(*m[2]),anchors=[
        dict(name=g['name'],osm=g['osm'],offset_m=round(f[0],2),snapped=f[1],lon=g['lon'],lat=g['lat'])
        for g,f in zip(anchors,(a,b))],radius_m=round(max(math.dist(p,m[2]) for p in pts),2))

def junction(x,y):
    a=[g for g in network()['intersections'] if {x,y}<=set(g['names'])]
    if x==y or len(a)!=1:return None
    g=a[0]
    return dict(name=' × '.join(sorted([x,y])),lon=g['lon'],lat=g['lat'],osm=[g['id']],kind='intersection',radius_m=0.)

def area(place):
    s=place.replace('内','內')
    if re.fullmatch('內港(南|北|以南)?(一帶|大部分低窪區域)?',s):
        names=['內港北雨水泵站','內港南雨水泵房']
        if '南' in s:names=names[1:]
        if '北' in s:names=names[:1]
        return [index()[a][0] for a in names]
    key={'青洲':'T_ILHA_VERDE','筷子基':'T_FAI_CHI_KEI','黑沙環':'T_AREIA_PRETA','黑沙环':'T_AREIA_PRETA','南灣':'T_PRAIA_GRANDE'}
    s=re.sub('(一帶)?(低窪地區|低窪區域)?$','',s)
    for g in engine.rows('typhoon_wind_pipeline/data/targets.csv') if s in key else []:
        if g['id']==key[s]:
            return [dict(name=g['name_zh']+' · 区域代理',lat=float(g['lat']),lon=float(g['lon']),
                         kind='district',source=g['source'],osm=[],registry=g['id'],radius_m=None)]
    return []

def resolve(text,mentions):
    # Pre-adjudicated status alone cannot validate a location. Reject a
    # forecast or conflicting predicate before accepting an intersection.
    blocked=r'預[測料計]|预[测料计]|有機會|可能|並沒|未有|未出現|未出现|並無|否認|演習|演练|高危區域|停電|停电'

    aliases,pattern=geo.lookup()
    def road(a):
        groups=aliases.get(a,[])
        if len(groups)==1:return groups[0]['name']
    roads=list(dict.fromkeys(road(m.group()) for m in pattern.finditer(text) if road(m.group())))
    if re.search('交界|交叉口|交會處|交汇处|交匯處|十字路口',text):
        if re.search(blocked,text):return [],['交界处状态需复核']
        confirmed={road(m.group()) for p in mentions if p in text for m in pattern.finditer(p)}
        if len(roads)!=2 or not set(roads)<=confirmed:
            return [],['路口两路名未唯一确认']
        g=junction(*roads)
        return ([('junction',g)],[]) if g else ([],['多节点或无共用节点'])
    if re.search(r'(?:[街路巷道]|一段)[，, ]?(?:由(?!於|于)|從|从)[^，,]{1,28}(?:至|到)',text):
        if re.search(blocked,text):return [],['路段状态需复核']
        route=None
        if '十六浦' in text and '栢港' in text and '巴素打爾古街' in roads:
            route='巴素打爾古街'
            anchors=network()['stops']
        elif '康公' in text and re.search('中[國国]{1,2}[貨货]公司',text) and '十月初五日街' in roads:
            route='十月初五日街'
            anchors=[index()['康公廟前地'][0],index()['中國國貨公司'][0]]
        if route and route in [road(p) for p in mentions] and len(anchors)==2:
            g=segment(route,anchors)
            if g:return [('landmark_segment',g)],[]
        return [],['路段端点需复核']
    found=[];reasons=[]
    for p in mentions:
        if not p or p not in text:continue
        if p in ('內港','內港一帶','内港','内港一帶') and any(re.match('[內内]港南',q) for q in mentions):continue
        clause=re.split('[，,]',text.split(p)[0])[-1]+text.split(p,1)[1].split('，')[0]
        if re.search('停止供電|停電|停止供电|停电|網絡|通訊',clause):
            reasons.append(p+' 仅涉及停电或通信');continue
        if re.search('預[測料計]|预[测料计]|有機會|可能|並沒|未有|未出現|並無|否認|演習|演练|高危區域',clause):
            reasons.append(p+' 有预测、假设或否定词');continue
        gs=area(p)
        if gs:
            found.extend(('district_sentinel',g) for g in gs)
        elif len(index().get(p,[]))==1 and p.endswith(('停車場','停车场')):
            found.append(('facility',index()[p][0]))
        elif road(p.removeprefix('路環')):
            g=aliases[p.removeprefix('路環')][0]
            if g['radius_m']>1000:reasons.append(p+' 道路范围过大')
            else:found.append(('street_vertex',g))
        else:reasons.append(p+' 无唯一匹配')
    return found,reasons

@lru_cache
def labels():
    data=json.loads(diagnose.OUT.read_bytes())
    d={r['id']:r for r in data['rows']}
    if len(d)!=len(data['rows']):raise ValueError('duplicate evidence')
    return d

def compile_event(e,rows=None,decisions=None):
    if rows is None:rows=engine.retrieve(e)
    if decisions is None:decisions=labels()
    by_id={};records=[];findings=[]
    for r in rows:
        d=decisions[r['id']]
        if d['hash']!=engine.digest(r['quote'].encode()) or d['event']!=e['event_id']:raise ValueError('stale evidence')
        if d['state']!='A':continue
        places=d['first'][1]
        if r['match']=='date_topic_only':found,reasons=[],['仅日期与主题关联']
        elif not places:found,reasons=[],['无明确地点']
        else:found,reasons=resolve(r['quote'],places)
        for kind,g in found:
            xy=geo.local(g)
            task=by_id.setdefault(tuple(xy),dict(name=g['name'],feature=g,xy=xy,rule=kind,evidence=[]))
            if r['id'] not in task['evidence']:task['evidence'].append(r['id'])
            findings.append(dict(evidence=r['id'],mention=g['name'],rule=kind,status='proxy',reason='',feature=g))
        for why in reasons:findings.append(dict(evidence=r['id'],mention='、'.join(places),rule='review',status='review',reason=why,feature=None))
        records.append(dict(r,state='两轮实况一致',place='、'.join(places),reason=' / '.join([d['first'][2],*reasons]),
              verdict='条件仿真' if found else '待核',location=None))
    return dict(event=e['event_id'],cutoff=e['T0'],policy='paired-evidence-v2',geo=geo.META,
        scanned=len(rows),records=records,findings=findings,tasks=list(by_id.values()),
        unselected_ids=[r['id'] for r in rows if decisions[r['id']]['state']!='A'])

if __name__=='__main__':
    audits=[compile_event(e) for e in engine.events.values()]
    for a in audits:
        if a['tasks']:print(a['event'],[t['name'] for t in a['tasks']])
    print(Counter(t['rule'] for a in audits for t in a['tasks']))
