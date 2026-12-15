"""Read-only, independent replay of archived flights, decisions, evidence and risk."""
from collections import Counter
from datetime import datetime
import json, math, itertools, sys
from pathlib import Path
import campaign as run
import diagnose, geo_policy, engine, benchmark
from paper_solver import instance, canonical_hash
from check_solution import check, tail_cvar
from model import arc

def verify_plan(pts,z,orders,winds,vals,lam):
    c=instance(pts,winds,.9,lam,90,2)
    sc=[]
    assert len(orders)==len(winds)==len(vals)
    for rs,w,value in zip(orders,c['winds'],vals):
        ends=[0.,0.];slots=[0,0];arr=[None]*len(pts);routes=[]
        for k,seq in rs:
            a=base=engine.BASES[z[k]]
            start=ends[k]
            for i in seq:
                ends[k]+=arc(a,pts[i],w,c)
                arr[i]=ends[k]
                a=pts[i]
            ends[k]+=arc(a,base,w,c)
            routes.append(dict(drone=k,slot=slots[k],home=z[k],targets=seq,start_min=start,finish_min=ends[k]))
            slots[k]+=1
        sc.append(dict(routes=routes,completion_min=arr,tardiness_min=[max(0.,t-2) for t in arr],finish_min=max(ends),loss=value))
    target=run.risk(vals,winds,lam)
    check(c,dict(selected_bases=z,home=z,scenarios=sc,objective=target['value']),tol=1e-7)
    return target

def verify_archive(folder):
    if not __debug__:raise RuntimeError('Requires assertions')
    load=lambda name:json.loads((folder/(name+'.json')).read_bytes())
    d=load('diagnoses')
    rows={r['id']:r for r in diagnose.collect()}
    assert len(d['rows'])==len(rows)==1402 and d['meta']['unique']==len({r['quote'] for r in rows.values()})
    assert len(set(r['id'] for r in d['rows']))==len(rows)
    for r in d['rows']:
        q=rows[r['id']]['quote']
        assert r['hash']==engine.digest(q.encode()) and rows[r['id']]['event']==r['event']
        for role in ('first','second'):
            s,places,evidence=r[role]
            assert s in diagnose.STATES and evidence and evidence in q and all(p and p in q for p in places)
        assert r['state']==(r['first'][0] if r['first'][:2]==r['second'][:2] else 'review')
    assert Counter(r['state'] for r in d['rows'])==d['meta']['states']
    assert len(d['requests'])==d['meta']['requests']
    charge=sum(x['charge'] for x in d['requests'])
    assert charge<=diagnose.LIMIT and charge/1e6==d['meta']['peak_cny']
    assert len({r['request_hash'] for r in d['requests']})==len(d['requests'])
    for part in ('input','output'):
        assert sum(x[part] for x in d['requests'])==d['meta'][part+'_tokens']
    assert d['meta']['records']==len(rows) and d['meta']['accepted_spans']==[d['meta']['unique']]*2
    h=load('history')
    assert h['diagnoses']==engine.digest((folder/'diagnoses.json').read_bytes())
    assert [a['event'] for a in h['events']]==list(engine.events)
    for a in h['events']:
        e=engine.events[a['event']]
        audit=geo_policy.compile_event(e)
        assert a['audit_sha256']==canonical_hash(audit) and a['tasks']==audit['tasks']
        assert a['cutoff']==e['T0'] and a['count']==audit['scanned'] and a['observed']==len(audit['records'])
        if not a['tasks']:
            assert a['status']=='NO_ADMITTED_TARGET'
            continue
        assert a['certificate']['evidence_sha256']==a['audit_sha256']
        assert a['status']==a['certificate']['status']
        _,w=engine.scenarios(e,6,42)
        assert w==a['winds']
        pts=[t['xy'] for t in a['tasks']]
        assert a['certificate']['instance_sha256']==canonical_hash(instance(pts,w,.9,.5,90,2))
        if a['status']=='INFEASIBLE':
            assert all(any(not run.pricing.Search(pts,z,v,90).ok.any(axis=0).all() for v in w)
                       for z in itertools.combinations(range(3),2))
            continue
        assert a['certificate']['verified_scenarios']==len(w)
        best=a['best']
        orders=[[[q['drone'],q['targets']] for q in p['routes']] for p in best['plans']]
        val=verify_plan(pts,best['z'],orders,w,[p['loss'] for p in best['plans']],.5)
        assert abs(val['value']-a['certificate']['ub'])<1e-6
        assert a['certificate']['lb']-1e-6<=a['comparison_value']<=val['value']+1e-6
    train=load('training');test=load('holdout')
    assert engine.digest((folder/'training.json').read_bytes())==test['train_sha256']
    assert train['network']==engine.digest(geo_policy.NETWORK.read_bytes())
    assert train['cutoff']==run.T0 and (train['stats'],train['winds'])==run.train_wind()
    assert (test['winds'],test['excluded'])==run.holdout()
    assert len(train['cases'])==len(test['cases'])==len(run.SIZES)*len(run.SEEDS)
    count=0
    for a,b,(s,n) in zip(train['cases'],test['cases'],itertools.product(run.SEEDS,run.SIZES)):
        assert a['seed']==s==b['seed'] and a['n']==n==b['n']
        assert a['nodes']==run.points(s)[0][:n]
        pts=[run.local(g) for g in a['nodes']]
        assert [r['z'] for r in a['patterns']]==[list(p) for p in itertools.combinations(range(3),2)]
        assert a['policies']==[run.choose(a['patterns'],train['winds'],lam) for lam in run.LAMBDAS]
        assert len(b['policies'])==2
        assert {tuple(r['z']) for r in b['patterns']}=={tuple(p['z']) for p in a['policies']}
        for w,records in [(train['winds'],a['patterns']),(test['winds'],b['patterns'])]:
            for r in records:
                assert r['status']=='VERIFIED' and len(r['lb'])==len(w)==len(r['seed_loss'])
                verify_plan(pts,r['z'],r['routes'],w,r['loss'],.5)
                assert all(lo<=v+1.e-7<=hi+2.e-7 for lo,v,hi in zip(r['lb'],r['loss'],r['seed_loss']))
                count+=len(w)
        for policy,o in zip(a['policies'],b['policies']):
            assert o['z']==policy['z'] and o['lam']==policy['lam']
            loss=next(r['loss'] for r in b['patterns'] if r['z']==o['z'])
            assert o['all']==run.risk(loss,test['winds'],o['lam'])
            for name in run.HELD:
                group=[v for v,r in zip(loss,test['winds']) if r['source']['catalog_event_id']==name]
                assert o[name]==run.risk(group,[dict(p=1/len(group)) for _ in group],o['lam'])
    perf=load('benchmark')
    assert [c['id'] for c in perf['cases']]==[canonical_hash(c) for c in benchmark.cases()]
    for case in perf['cases']:
        assert canonical_hash(case['instance'])==case['id']
        cost=benchmark.oracle(case['instance'])[1]
        assert math.isclose(cost,case['oracle'],abs_tol=1e-9)
        assert Counter(x['method'] for x in case['runs'])==dict.fromkeys(benchmark.METHODS,perf['repetitions'])
        for x in case['runs']:
            if x['lb'] is not None:assert x['lb']<=cost+2e-6
            if x['ub'] is not None:assert x['checked'] and x['ub']>=cost-2e-6
            if x['status']=='OPTIMAL_TOL':assert abs(x['ub']-cost)<2e-6
    scale=load('scale_check')
    assert scale['train_sha256']==test['train_sha256']
    assert [r['n'] for r in scale['rows']]==list(run.SIZES)
    for r in scale['rows']:
        p=next(x for x in train['cases'] if x['seed']==r['seed'] and x['n']==r['n'])['policies'][1]
        assert all(abs(r['lbbd'][k]-p[k])<1.e-6 for k in ('lb','ub'))
    dp=load('exact_ten')
    assert dp['train_sha256']==test['train_sha256'] and len(dp['cases'])==5
    assert sorted(c['seed'] for c in dp['cases'])==sorted(run.SEEDS)
    for row in dp['cases']:
        assert len(row['patterns'])==len(row['held_patterns'])==3
        assert len(row['policies'])==len(row['holdout'])==2
        case=next(c for c in train['cases'] if c['seed']==row['seed'] and c['n']==10)
        points=[run.local(g) for g in case['nodes']]
        for p,q in zip(case['patterns'],row['patterns']):
            assert p['z']==q['z']
            assert all(lo-1e-7<=v<=hi+1e-7 for lo,v,hi in zip(p['lb'],q['loss'],p['loss']))
            verify_plan(points,q['z'],q['routes'],train['winds'],q['loss'],.5)
        for q in row['held_patterns']:
            verify_plan(points,q['z'],q['routes'],test['winds'],q['loss'],.5)
        for p,q in zip(row['policies'],row['holdout']):
            assert p==run.choose(row['patterns'],train['winds'],p['lam'])
            assert p['z']==q['z']
            held=row['held_patterns'][p['index']]
            assert held['z']==q['z']
            assert q==dict(z=p['z'],**run.risk(held['loss'],test['winds'],p['lam']))
    if (folder/'sensitivity.json').exists():
        sensitivity=load('sensitivity')
        assert sensitivity['train_sha256']==test['train_sha256']
        _,winds=engine.scenarios(dict(engine.events[run.HELD[0]],T0=run.T0),150,42)
        assert winds==sensitivity['winds'] and len(sensitivity['cases'])==5
        for row in sensitivity['cases']:
            pts=[run.local(g) for g in run.points(row['seed'])[0][:10]]
            ref=next(c for c in dp['cases'] if c['seed']==row['seed'])
            assert len(row['patterns'])==3 and len(row['policies'])==2
            for p in row['patterns']:
                verify_plan(pts,p['z'],p['routes'],winds,p['loss'],.5)
            for pair in row['policies']:
                old=run.choose(ref['patterns'],train['winds'],pair['lam'])
                new=run.choose(row['patterns'],winds,pair['lam'])
                held=run.risk(row['patterns'][old['index']]['loss'],winds,pair['lam'])
                assert pair['old_z']==old['z'] and pair['new_z']==new['z']
                assert pair['value30']==old['value'] and pair['value150']==new['value']
                assert abs(pair['frozen_on150']-held['value'])<1.e-8
                assert abs(pair['regret']-(held['value']-new['value']))<1e-8
    if (folder/'ablation.json').exists():
        ab=load('ablation')
        assert ab['train_sha256']==test['train_sha256'] and len(ab['cases'])==25
        for a,b in zip(train['cases'],ab['cases']):
            assert (a['seed'],a['n'])==(b['seed'],b['n'])
            seed,root,branch=b['variants']
            for p,s,r,q in zip(a['patterns'],seed['patterns'],root['patterns'],branch['patterns']):
                assert p['z']==s['z']==r['z']==q['z']
                assert all(abs(x-y)<1e-7 for x,y in zip(p['loss'],q['loss']))
                assert all(max(x,y)<=v+1e-7 for x,y,v in zip(q['loss'],r['loss'],s['loss']))
    repeated=0
    if (folder/'paired_scale.json').exists():
        paired=load('paired_scale')
        assert paired['train_sha256']==test['train_sha256'] and paired['limit']==30
        assert paired['repetitions']==3 and len(paired['rows'])==18
        expected=set(itertools.product((10,20),range(3),('arc_milp','price1','price2')))
        for row in paired['rows']:
            expected.remove((row['n'],row['rep'],row['method']))
            assert row['seed']==42 and math.isfinite(row['wall_s']) and row['wall_s']>0
            assert row['within_nominal_budget']==(row['wall_s']<=paired['limit'])
            ref=next(c for c in train['cases'] if c['n']==row['n'] and c['seed']==42)['policies'][1]
            assert row['lb'] is None or row['lb']<=ref['ub']+1e-6
            assert row['ub'] is None or row['ub']>=ref['lb']-1e-6
            if row['method']!='arc_milp':
                assert max(abs(row[k]-ref[k]) for k in ('lb','ub'))<1e-6
            if row['lb'] is not None and row['ub'] is not None:
                assert row['lb']<=row['ub']+1e-6
        assert not expected
        repeated=len(paired['rows'])
    return dict(repeated=repeated,evidence=len(rows),events=len(h['events']),plans=count,pairs=len(perf['cases']),scales=len(scale['rows']),
        training_sha256=test['train_sha256'],diagnoses_sha256=h['diagnoses'])

def summary(v):
    print('PASS',v['evidence'],'evidence records,',v['events'],'windows,',v['plans'],'verified scenario plans,',
          v['pairs'],'paired benchmarks,',v['scales'],'duty LBBD masters,',v['repeated'],'repeated scale runs')
if __name__=='__main__':summary(verify_archive(run.OUT))
