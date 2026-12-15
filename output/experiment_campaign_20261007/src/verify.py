"""Reproducible cross-solver regression suite; no raw data or license changes."""
import argparse
import copy
import hashlib
import importlib.util
import itertools
import json
import platform
import sys
from pathlib import Path

import numpy as np
import scipy
from model import run, generate_routes
from check_solution import check, tail_cvar

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'


def cases():
    formal=json.loads((ROOT/'formal_config.json').read_text())
    m=copy.deepcopy(formal)
    m.update(version='micro-regression-original-20260907',types=[
        dict(name='H1',battery_wh=80,air_cost_per_min=1,count=1),
        dict(name='H2',battery_wh=120,air_cost_per_min=1.8,count=1)],
        takeoff_min=0,landing_min=0,takeoff_wh=0,landing_wh=0,
        deadlines_min=[3,4,5],t_ref=20,c_ref=50)
    rn=copy.deepcopy(m);rn['risk_weight']=0
    frac=copy.deepcopy(m);frac['alpha']=0.6
    p2=copy.deepcopy(formal);p2['p']=2
    for typ in p2['types']:typ['count']=2
    p2['targets']=p2['targets'][:2];p2['service_min']=[2]*2;p2['deadlines_min']=[30]*2;p2['priority']=[1]*2
    inv=copy.deepcopy(m);inv['p']=2
    unsafe=copy.deepcopy(m);unsafe['winds']=[dict(east_ms=16,north_ms=0,prob=1)]
    battery=copy.deepcopy(m)
    for typ in battery['types']:typ['battery_wh']=1
    turn=copy.deepcopy(m);turn['bases']=[[0,0]];turn['targets']=[[900,0],[900,1],[900,-1]]
    turn['winds']=[dict(east_ms=0,north_ms=0,prob=1)]
    for typ in turn['types']:typ['battery_wh']=50
    return dict(micro=m,risk_neutral=rn,fractional_cvar=frac,formal_smoke=formal,
                two_bases=p2,inventory_infeasible=inv,wind_infeasible=unsafe,
                battery_infeasible=battery,forced_turnaround=turn)


def reference(c):
    path=ROOT.parent/'verification_results/two_stage_model_20260907/check_micro_model.py'
    spec=importlib.util.spec_from_file_location('independent_micro',path)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    vals=[]
    for j,b in enumerate(old.BASES):
        ls=[old.recourse(b,w)['best']['loss'] for w in old.WINDS]
        obj=sum(p*l for p,l in zip(old.PROBS,ls))+c['risk_weight']*old.cvar(ls,old.PROBS,c['alpha'])
        vals.append(dict(base=j,losses=ls,objective=obj))
    return min(vals,key=lambda x:x['objective'])


def audit():
    summaries={};missing=[]
    for name,c in cases().items():
        folder=OUT/name
        if not all((folder/f'{s}_result.json').exists() for s in ['highs','copt']):
            missing.append(name);continue
        a,b=[json.loads((folder/f'{s}_result.json').read_text()) for s in ['highs','copt']]
        for field in ['instance_sha256','lp_sha256','builder_sha256']:assert a[field]==b[field],(name,field)
        assert a['lp_sha256']==hashlib.sha256((folder/'model.lp').read_bytes()).hexdigest()
        assert a['instance_sha256']==hashlib.sha256((folder/'instance.json').read_bytes()).hexdigest()
        assert a['builder_sha256']==hashlib.sha256((ROOT/'model.py').read_bytes()).hexdigest()
        assert a['route_set_complete'] and b['route_set_complete']
        if name.endswith('infeasible'):
            assert a['infeasible'] and b['infeasible'],name
            summaries[name]=dict(status='infeasible_agreement',highs_status=a['status'],copt_status=b['status'])
            continue
        assert a['optimal'] and b['optimal'],name
        av,bv=a['objective'],b['objective']
        assert abs(av-bv)<1e-6*(1+abs(av)),(name,av,bv)
        for r in [a,b]:
            assert abs(r['bound']-r['objective'])<1e-6*(1+abs(r['objective']))
            assert r['independent_check']['passed']
        sa,sb=[json.loads((folder/f'{s}_solution.json').read_text()) for s in ['highs','copt']]
        ref=reference(c) if name in ['micro','risk_neutral','fractional_cvar'] else None
        if ref: assert abs(ref['objective']-av)<1e-6
        if name=='forced_turnaround':
            assert any(q['slot']>=1 for q in sa['scenarios'][0]['routes'])
        summaries[name]=dict(status='optimal_agreement',highs_objective=av,copt_objective=bv,
                             highs_bound=a['bound'],copt_bound=b['bound'],
                             highs_gap=a['gap'],copt_gap=b['gap'],
                             independent_enumeration=ref,
                             selected_bases_highs=sa['selected_bases'],selected_bases_copt=sb['selected_bases'],
                             same_route_sequence=sa['scenarios']==sb['scenarios'],
                             solution_note='Different optimal schedules/idle-drone homes allowed; both physically checked.')
    extra={}
    c=cases()['micro'];q,stats=generate_routes(c,1,1,c['winds'][0],cap=2)
    assert not stats['complete'];extra['route_cap_marks_incomplete']=True
    assert abs(tail_cvar([1,2,10],[.8,.15,.05],.9)-6)<1e-10
    extra['fractional_tail_mass_equals_6']=True
    path=ROOT.parent/'verification_results/two_stage_model_20260907/check_micro_model.py'
    spec=importlib.util.spec_from_file_location('route_oracle',path)
    oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
    for j,b in enumerate(oracle.BASES):
        for h in range(2):
            for oi,w in enumerate(oracle.WINDS):
                got,st=generate_routes(c,j,h,c['winds'][oi])
                expected={}
                for size in range(1,4):
                    for seq in itertools.permutations(range(3),size):
                        q=oracle.route(b,seq,w)
                        if q and q['energy']<=(1-c['reserve'])*c['types'][h]['battery_wh']+1e-9:expected[seq]=q
                assert st['complete'] and {tuple(q['seq']) for q in got}==set(expected)
                for q in got:
                    refq=expected[tuple(q['seq'])]
                    assert abs(q['energy']-refq['energy'])<1e-9 and abs(q['duration']-refq['duration'])<1e-9
    extra['all_micro_routes_match_independent_permutations']=True
    if (OUT/'micro/highs_solution.json').exists():
        original=json.loads((OUT/'micro/highs_solution.json').read_text())
        mutations={}
        q=copy.deepcopy(original);q['scenarios'][0]['routes'][0]['start_min']+=1;mutations['bad_start']=q
        q=copy.deepcopy(original);q['scenarios'][0]['routes'][0]['targets']*=2;mutations['duplicate_target']=q
        q=copy.deepcopy(original);q['home'][0]=1-q['home'][0];mutations['changed_home']=q
        q=copy.deepcopy(original);q['objective']+=.1;mutations['bad_objective']=q
        q=copy.deepcopy(original);q['scenarios'][0]['tardiness_min'][0]+=1;mutations['bad_lateness']=q
        for name,sol in mutations.items():
            try:check(c,sol)
            except (AssertionError,IndexError,KeyError):extra['reject_'+name]=True
            else:raise AssertionError('Checker accepted mutation '+name)
    sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')}
    sources['formal_config.json']=hashlib.sha256((ROOT/'formal_config.json').read_bytes()).hexdigest()
    report=dict(version='multistop-v1-20260907',complete=not missing,missing=missing,cases=summaries,
                extra_tests=extra,environment=dict(python=sys.version,executable=sys.executable,
                platform=platform.platform(),numpy=np.__version__,scipy=scipy.__version__),source_sha256=sources,
                scope='Tiny synthetic correctness regressions, not completed Macau or large-scale performance experiments.')
    OUT.mkdir(exist_ok=True)
    (OUT/'cross_validation.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--solver',choices=['highs','copt']);p.add_argument('--audit',action='store_true')
    p.add_argument('--case');p.add_argument('--seconds',type=float,default=120);a=p.parse_args()
    if a.solver:
        for name,c in cases().items():
            if a.case and name!=a.case:continue
            print('CASE '+name,flush=True);run(c,OUT/name,a.solver,a.seconds)
    if a.audit:audit()
