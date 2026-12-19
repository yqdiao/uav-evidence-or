"""Offline end-to-end validation. Never send a paid request."""
import csv,json,math,sys,tempfile
from pathlib import Path
import engine, mission
from datetime import datetime
from unittest.mock import patch

def test_gate():
    with tempfile.TemporaryDirectory() as temp,patch.object(mission,'CACHE',Path(temp)), \
         patch.object(engine,'config',return_value=('test-only','deepseek-flash')), \
         patch.object(mission.diagnose,'ask',side_effect=AssertionError('network forbidden')):
        a=dict(event='2017-08',mode='M')
        p=mission.prepare(a)
        assert len(p['jobs'])==2 and 0<p['reserve']<50000
        for args in [dict(signature='wrong',paid=True),dict(signature=p['signature'],paid=False)]:
            try:mission.run(dict(a,**args))
            except mission.Invalid:pass
            else:raise AssertionError('payment guard')
        (Path(temp)/(p['jobs'][0]['hash']+'.json')).write_text('{"charge":500000}')
        assert mission.prepare(a)['blocked']
        assert mission.prepare(dict(event='2018-06',mode='S',page=1))['blocked']
        assert not mission.prepare(dict(event='2018-06'))['blocked']

def replay(event):
    a=dict(event=event,mode='archive',n=6)
    pre=mission.prepare(a)
    assert not pre['jobs']
    p=mission.run(dict(a,signature=pre['signature']))
    assert p['estimate']==0
    e=p['event']
    t=datetime.fromisoformat(e['T0'])
    assert all(datetime.fromisoformat(r['published'])<=t for r in p['rows'])
    assert all(datetime.fromisoformat(w['source']['timestamp'])<t for w in p['winds'])
    assert all(engine.events[k]['storm_id']!=e['storm_id'] for k in p['training']['train_ids'])
    json.dumps(p,allow_nan=False)
    v=dict(event=event,name=e['simplified'],cutoff=e['T0'],quotes=len(p['rows']),targets=len(p['audit']['tasks']),
           train=len(p['training']['train_ids']),winds=len(p['winds']),status=p.get('status','NO_TARGET' if not p['audit']['tasks'] else 'NO_WIND'),
           sha=p.get('sha',''))
    if v['status']=='NO_TARGET':
        v['status']='NO_SNIPPET' if not p['rows'] else ('NO_LOCATION' if p['audit']['records'] else 'NO_AGREED_ACTUAL')
    if 'case' in p:
        assert len(p['trace'])==24
        assert math.isclose(sum(w['p'] for w in p['winds']),1)
        for k,pol in enumerate(p['case']['policies']):
            prefix=['neutral_','averse_'][k]
            v.update({prefix+x:pol[x] for x in ['lb','ub','mean','cvar','gap']})
            v[prefix+'z']=' '.join('B'+str(i+1) for i in pol['z'])
            series=[r['bounds'][k] for r in p['trace']]
            for left,right in zip(series,series[1:]):
                assert right['lb']>=left['lb']-1e-7
                if left['ub'] is not None:assert right['ub']<=left['ub']+1e-7
    return v

if __name__=='__main__':
    test_gate()
    rows=[]
    for event in engine.events:
        v=replay(event);rows.append(v)
        if v['targets']:print(event,v['targets'],v['status'],flush=True)
    out=Path(__file__).with_name('mission_windows.csv')
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
        w.writeheader();w.writerows(rows)
    print(len(rows),sum(v['quotes'] for v in rows),sum(v['targets'] for v in rows))
