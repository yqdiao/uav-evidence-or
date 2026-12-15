"""Offline regression for geography, inference boundaries, and master cuts."""
from engine import events, scenarios, recourse
from compile_tasks import compile_event, classify
from paper_solver import instance, solve
from p0_benders import normalize_z
from research import crosscheck
from structural_cuts import eval_affine_cut
import itertools, math

def test():
    for s in ['現時至凌晨3時內港一帶會因天文潮出現輕微水浸','預計內港將出現水浸','月前曾出現水浸','目前下環街未出現水浸']:
        assert not classify(dict(quote=s,match='title_name',id='test'))
    d=compile_event(events['2017-08'])
    assert len(d['tasks'])==2
    assert all(t['rule']=='street_vertex' for t in d['tasks'])
    assert not compile_event(events['2020-05'])['tasks']
    assert len(compile_event(events['2023-01'])['tasks'])==2
    pts=[t['xy'] for t in d['tasks']]
    _,winds=scenarios(events['2017-08'],3,42)
    for p,lam,battery in [(1,0,90),(2,.5,90),(1,.5,1)]:
        c=instance(pts,winds,.9,lam,battery,p)
        result=solve(c)
        val=crosscheck(result)
        if battery==1:
            assert val is None and result['certificate']['status']=='INFEASIBLE'
            continue
        assert math.isclose(val,result['best']['value'],abs_tol=1e-6)
        for homes in itertools.product(range(3),repeat=2):
            if len(set(homes))!=p:continue
            z=normalize_z(c,[int(a==j) for j in range(3) for a in homes])
            losses=[recourse(homes,pts,w,battery)['loss'] for w in winds]
            for cut in result['cuts']:
                if cut['kind']=='COVERAGE':continue
                assert eval_affine_cut(cut,z)<=losses[int(cut['scenario_id'][1:])]+1e-6
    print('PASS geometry, forecast exclusions, exact p, zero risk, infeasibility, extensive MILP and cuts')
if __name__=='__main__':test()
