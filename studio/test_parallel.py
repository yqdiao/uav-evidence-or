"""Cross-check the integrated master, its cuts and its risk envelope."""
import itertools,json
import numpy as np
from scipy.optimize import linprog
import parallel_fleet as pf
from mixed_master import Master,score
from risk_path import OUT,read
from test_frontier import brute
from mixed_study import CAPS
def risk_tests():
    rng=np.random.default_rng(21)
    for m in (2,5,30):
        for rho in (0.,.005,.03,.1,.3,1.):
            loss=rng.random(m);p=rng.dirichlet(np.ones(m));eye=np.eye(m)
            # Joint LP over an alternative law q, tail mass r and |q-p|.
            a=.9;zero=np.zeros_like(eye)
            A=np.block([[eye,zero,-eye],[-eye,zero,-eye],[-eye,(1-a)*eye,zero]])
            B=np.block([[np.ones(m),np.zeros(2*m)],[np.zeros(m),np.ones(m),np.zeros(m)]])
            op=linprog(np.r_[np.zeros(m),-loss,np.zeros(m)],np.vstack([A,np.r_[np.zeros(2*m),np.ones(m)]]),
                       np.r_[p,-p,np.zeros(m),2*rho],B,[1,1],method='highs', options={'threads':1})
            assert op.success and abs(-op.fun-score(loss,p,a,.5,rho)['worst'])<1e-8
def small():
    c=pf.instance(42,10);c.update(pts=[[0,0],[2500,-500],[4000,2000],[-900,0]],n=4)
    c['winds']=[dict(u=0,v=0,p=.3),dict(u=5,v=-4,p=.7)]
    with pf.pool(2) as pool:
        for cap in CAPS:
            c['capacity']=list(cap)
            a=pf.solve(c,pool,radius=.03)
            assert a['status']=='OPTIMAL_TOL'
            opts=[]
            for z in a['homes']:
                vals=[brute(c['pts'],c['bases'],z,c['kinds'],w) for w in c['winds']]
                opts.append(score(vals,[.3,.7],*a['risk'])['value'])
                for batch in a['batches']:
                    for t,r in enumerate(batch):
                        cut=r['affine']
                        assert cut['constant']+sum(cut['coef'][k][j] for k,j in enumerate(z))<=vals[t]+1e-8
            assert abs(min(opts)-a['result']['ub'])<1.e-7
            assert pf.solve(c,pool,limit=1)['status'] in ('BOUNDED','OPTIMAL_TOL')
        c['pts'][0]=[100000,0]
        assert pf.solve(c,pool)['status']=='INFEASIBLE'
        c['capacity']=[0]*4
        assert pf.solve(c,pool)['status']=='INFEASIBLE'
if __name__=='__main__':
    risk_tests();small()
    import large_lbbd
    c=pf.instance(42,30)
    c['winds']=[dict(u=0,v=0,p=.25),dict(u=4,v=2,p=.75)]
    x=large_lbbd.solve_fleet(c,limit=2,workers=2,polish=1,radius=.025)
    assert len(x['passes'])==3 and x['result']['lb']>=x['first_result']['lb']-1e-8
    assert x['result']['ub']<=x['first_result']['ub']+1e-8
    assert len(x['trace'])==2 and x['status']=='BOUNDED'
    print('PASS TV LP / exhaustive recourse / all-home cuts / infeasible / limit')
