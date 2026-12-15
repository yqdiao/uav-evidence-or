"""E5 planning ablations, numerical E7, and small monolithic comparisons."""
import copy,json,math,time
from pathlib import Path
import model
import p0_benders
from campaign_solver import solve_instance,solve_linear,evaluate_deployment,save_json
from run_error_campaign import read,evaluate_reference,selected_id,evaluation_row

ROOT=Path(__file__).resolve().parents[1]
def e5():
    rows=[]
    for name in read('configs/numerical_protocol.json')['geometry_references']:
        ref=read(f'data/references/{name}.json');ev,opt=evaluate_reference(ref)
        clean=read(f'results/E2/{name}__clean__0__0.json');cleanid=selected_id(ref,clean)
        for variant in ['risk_neutral','no_wind','mean_vector','centroid_site']:
            c=copy.deepcopy(ref)
            if variant=='risk_neutral':c['risk_weight']=0
            if variant=='no_wind':c['winds']=[dict(east_ms=0.,north_ms=0.,prob=1.)]
            if variant=='mean_vector':
                c['winds']=[dict(east_ms=sum(w['prob']*w['east_ms'] for w in c['winds']),
                                 north_ms=sum(w['prob']*w['north_ms'] for w in c['winds']),prob=1.)]
            if variant=='centroid_site':
                tick=time.perf_counter()
                center=[sum(t[d] for t in c['targets'])/len(c['targets']) for d in [0,1]]
                bid=min(range(len(c['bases'])),key=lambda j:sum((c['bases'][j][d]-center[d])**2 for d in [0,1]))
                base=c['base_ids'][bid];r=dict(status='HEURISTIC',seconds=time.perf_counter()-tick,absolute_gap=None)
            else:
                path=ROOT/f'results/E5/{name}_{variant}.json'
                if path.exists():r=json.loads(path.read_text())
                else:r=solve_instance(c,budget=20,output=path)
                base=selected_id(c,r)
            rows.append(dict(reference=name,variant=variant,status=r['status'],selected_base=base,
                seconds=r['seconds'],gap=r['absolute_gap'],**evaluation_row(base,ev,opt,cleanid)))
            save_json(ROOT/'results/E5_summary.json',rows)
            print('E5',name,variant,r['status'],base,flush=True)
    # Separately compare route families on fixed deployments; full routes
    # mathematically contain singleton routes. This does not imply strict gain.
    route_rows=[];original=model.generate_routes
    def singleton_routes(*args,**kwargs):
        routes,stats=original(*args,**kwargs)
        filtered=[r for r in routes if len(r['seq'])==1]
        return filtered,{**stats,'routes':len(filtered)}
    for name in read('configs/numerical_protocol.json')['geometry_references']:
        c=read(f'data/references/{name}.json')
        clean=read(f'results/E2/{name}__clean__0__0.json')
        if not clean.get('incumbent'):continue
        z=clean['incumbent']['z'];a=evaluate_deployment(c,z,20)
        try:
            model.generate_routes=singleton_routes
            p0_benders.generate_routes=singleton_routes
            b=evaluate_deployment(c,z,20)
        finally:
            model.generate_routes=original
            p0_benders.generate_routes=original
        route_rows.append(dict(reference=name,comparison_scope='fixed clean deployment and training winds',full=a,singleton=b))
        save_json(ROOT/'results/E5_route_family.json',route_rows)

def e7():
    rows=[]
    for s in [30,150]:
        c=read('src/formal_config.json');c['winds']=read(f'data/scenarios_{s}.json')
        for budget in [.05,.2,1.,5.]:
            for workers in [1,2]:
                key=f'S{s}_B{budget}_w{workers}'
                path=ROOT/f'results/E7/{key}.json'
                if path.exists():r=json.loads(path.read_text())
                else:r=solve_instance(c,budget=budget,workers=workers,output=path)
                if r['incumbent']:
                    # Post-run checker is offline audit; not part of returned
                    # real-time output, and cannot replace its recorded UB.
                    from p0_benders import independent_check,normalize_z
                    for w,sol in zip(c['winds'],r['incumbent']['solutions']):
                        assert independent_check(c,w,normalize_z(c,r['incumbent']['z']),sol)['passed']
                keys=['status','LB','UB','absolute_gap','seconds','deadline_overrun_seconds',
                      'certificate_valid','first_feasible_seconds','certified_pairs']
                rows.append(dict(scenarios=s,budget=budget,workers=workers,**{k:r[k] for k in keys}))
                save_json(ROOT/'results/E7_summary.json',rows)
                print('E7',key,r['status'],round(r['seconds'],3),flush=True)

def s3():
    rows=[]
    for s in [3,30]:
        c=read('src/formal_config.json')
        if s==30:c['winds']=read('data/scenarios_30.json')
        begin=time.perf_counter();deadline=begin+60;old=model.ROUTE_DEADLINE
        try:
            model.ROUTE_DEADLINE=deadline;mdl,meta=model.build(c,cap=500)
            assert meta['complete']
            prep=time.perf_counter()-begin;r=solve_linear(mdl,False,deadline)
            r.pop('x',None)
            r.update(scenarios=s,seconds_including_preprocessing=time.perf_counter()-begin,
                     preprocessing_seconds=prep,rows=len(mdl.rows),variables=len(mdl.names),solver_threads=1)
            rows.append(r)
        finally:model.ROUTE_DEADLINE=old
        paired=solve_instance(c,budget=60,workers=1,
            output=ROOT/f'results/S3/LBBD_S{s}.json')
        r['paired_lbbd']={k:paired[k] for k in ['status','LB','UB','seconds','absolute_gap']}
        if r['status']=='OPTIMAL' and paired['tolerance_certified']:
            assert abs(r['objective']-paired['UB'])<1e-7
        save_json(ROOT/'results/S3_summary.json',rows);print('S3',s,r['status'],flush=True)

if __name__=='__main__':
    import sys
    if '--remaining' not in sys.argv:e5()
    e7();s3()
