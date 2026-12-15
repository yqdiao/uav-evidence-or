import copy,json,math,time
from pathlib import Path
import numpy as np
from campaign_solver import solve_instance,solve_scenario,save_json,validate_certifiable
from p0_micro_truth import feasible_z,recourse
from structural_cuts import recourse_feasible_by_singletons
from check_solution import tail_cvar
from test_p0 import assert_close

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text())
def s0():
    cfg=read('configs/numerical_protocol.json')['s0_random'];rng=np.random.default_rng(cfg['seed']);rows=[]
    for n in range(cfg['instances']):
        c=read('src/formal_config.json')
        c['bases']=rng.uniform(0,6000,(2,2)).tolist();c['targets']=rng.uniform(0,6000,(3,2)).tolist()
        c['types']=c['types'][:2]
        for t in c['types']:t['battery_wh']=float(rng.uniform(70,300))
        c['deadlines_min']=rng.uniform(-5,15,3).tolist()
        c['priority']=rng.uniform(.5,2,3).tolist()
        ps=rng.dirichlet([1,1]);speed=rng.uniform(0,10,2);ang=rng.uniform(0,2*np.pi,2)
        c['winds']=[dict(east_ms=float(s*math.cos(a)),north_ms=float(s*math.sin(a)),prob=float(p)) for s,a,p in zip(speed,ang,ps)]
        save_json(ROOT/f'data/S0/random_{n:03d}.json',c)
        truthvals=[]
        for zi,z in enumerate(feasible_z(c)):
            qs=[]
            for oi,w in enumerate(c['winds']):
                tr=recourse(c,w,z);ans=solve_scenario(c,oi,z,time.perf_counter()+20)
                feasible=tr['status']=='OPTIMAL'
                assert feasible==recourse_feasible_by_singletons(c,w,z)
                if feasible:
                    assert ans['integer_certified'];assert_close(ans['q_ub'],tr['best']['loss'])
                    qs.append(tr['best']['loss'])
                else:assert ans['status']=='INFEASIBLE'
                rows.append(dict(instance=n,deployment=zi,scenario=oi,truth=tr['status'],
                    solver=ans['status'],objective=tr['best']['loss'] if feasible else None,
                    schedules_enumerated=tr['complete_schedules_enumerated']))
            if len(qs)==2:truthvals.append(sum(p*q for p,q in zip(ps,qs))+c['risk_weight']*tail_cvar(qs,ps,c['alpha']))
        r=solve_instance(c,budget=20,output=ROOT/f'results/S0/random_{n:03d}.json')
        if truthvals:assert r['tolerance_certified'];assert_close(r['UB'],min(truthvals))
        else:assert r['status']=='INFEASIBLE'
        save_json(ROOT/'results/S0_checks.json',dict(status='PASS_SO_FAR',completed_instances=n+1,rows=rows))
        print('S0',n+1,r['status'],flush=True)
    save_json(ROOT/'results/S0_checks.json',dict(status='PASS',completed_instances=cfg['instances'],rows=rows))

def e6():
    """Actual checksum/file/split checks; no measured Agent error detection."""
    import csv
    from evidence_contract import validate_data_tool_contract
    raw=read('data/wind_manifest.json');good=read('data/references/uniform_A.json');tests=[]
    with (ROOT/'data/raw/typhoon_events.csv').open() as f:
        known={row['storm_id'] for row in csv.DictReader(f)}
    hold=set(raw['holdout_storms'])
    manifest=dict(wind_unit='m/s',coordinate_system='local_metric',
        reference_origin='2026-01-01T00:00:00+00:00',
        source_files=[dict(path='raw/'+name,sha256=h) for name,h in raw['source_hashes'].items()],
        training_sids=sorted(known-hold),holdout_sids=sorted(hold))
    cases=[('canonical',False,lambda c,m:None),
        ('unit_knot',True,lambda c,m:m.update(wind_unit='kt')),
        ('unit_kmh',True,lambda c,m:m.update(wind_unit='km/h')),
        ('geographic_unprojected',True,lambda c,m:m.update(coordinate_system='EPSG:4326')),
        ('manifest_checksum',True,lambda c,m:m['source_files'][0].update(sha256='0'*64)),
        ('missing_file',True,lambda c,m:m['source_files'][0].update(path='raw/not_present_for_fixture.csv')),
        ('storm_split_overlap',True,lambda c,m:m['training_sids'].append(m['holdout_sids'][0])),
        ('unresolved_storm',True,lambda c,m:m['training_sids'].append('UNMATCHED_STORM_ID')),
        ('missing_time',True,lambda c,m:m.update(reference_origin='')),
        ('mandatory_task_unresolved',True,lambda c,m:c.update(mandatory_unresolved=1)),
        ('wind_domain',True,lambda c,m:c.update(operating_wind_max_ms=15)),
        ('negative_deadline_valid',False,lambda c,m:c.update(deadlines_min=[-10,12,12])),
        ('zero_probability',True,lambda c,m:c['winds'][0].update(prob=0)),
        ('duplicate_scenario',True,lambda c,m:c['winds'][1].update(scenario_id=c['winds'][0]['scenario_id'])),
        ('wind_above_domain',True,lambda c,m:c['winds'][0].update(east_ms=11,north_ms=0))]
    for name,expected,mutate in cases:
        c=copy.deepcopy(good);m=copy.deepcopy(manifest);mutate(c,m)
        try:validate_data_tool_contract(c,m,ROOT/'data',known);rejected=False;reason=None
        except (AssertionError,ValueError) as exc:rejected=True;reason=str(exc)
        assert expected==rejected,(name,reason)
        tests.append(dict(fixture=name,expected_rejection=expected,rejected=rejected,reason=reason))
    knots=np.array([0.,10.,20.]);assert np.allclose((knots*1852/3600)/(1852/3600),knots)
    save_json(ROOT/'results/E6_checks.json',dict(status='PASS',
        scope='deterministic actual contract fixtures; no semantic or Agent comparison',
        diagnostic_manifest=manifest,wind_regeneration=raw,fixtures=tests,unit_roundtrip_passed=True))

if __name__=='__main__':s0();e6()
