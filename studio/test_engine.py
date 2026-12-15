from engine import *
def compare(r):
    # Independent first stage exhaustive search and weighted upper-tail integration
    values=[]
    for j in range(3):
        for k in range(j,3):
            pairs=[]
            for w in r['winds']:
                p=recourse((j,k),DEMO,w,r['params']['battery'])
                if not p:break
                pairs.append((p['loss'],w['p']))
                assert sorted(i for d in p['drones'] for i in d['arrivals'])==list(range(4))
                assert all(l['wh']<=.8*r['params']['battery']+1e-8 for d in p['drones'] for l in d['sorties'])
            else:
                rest=1-r['params']['alpha']
                tail=0
                for loss,mass in sorted(pairs,reverse=True):
                    take=min(mass,rest)
                    tail+=loss*take
                    rest-=take
                values.append(sum(x*y for x,y in pairs)+r['params']['lam']*tail/(1-r['params']['alpha']))
    if values:assert math.isclose(min(values),r['result']['best']['value'],abs_tol=1e-9)
    else:assert r['result']['best'] is None
for e in events.values():
    stats,w=scenarios(e,3,42)
    if w:
        assert abs(sum(v['p'] for v in w)-1)<1e-9
        assert all(events[k]['storm_id']!=e['storm_id'] and datetime.fromisoformat(events[k]['wind_end_utc'])<datetime.fromisoformat(e['T0']) for k in stats['train_ids'])
    assert all(datetime.fromisoformat(x['published'])<=datetime.fromisoformat(e['T0']) for x in retrieve(e))
for args in ({},{'alpha':.65,'battery':30},{'battery':1},{'lam':0,'n':12}):compare(run(**args))
assert run('2017-01')['result'] is None
print('PASS',len(events),'windows, 4 risk/energy cases')
