"""Check deployment cuts on unseen homes, pricing boxes and an explicit infeasibility case."""
from paper6_exact import *
import dual_fleet, branch_fleet, exact_price
def audit(folder):
    results=[]
    with np.load(folder/'dp.npz') as dp:
        for seed in SEEDS:
            c=case(8,seed)
            x=dp[f's{seed}_1.0']
            for o,w in enumerate(c['winds']):
                ref=(seed+o)%len(Z)
                args=c['pts'],c['bases'],Z[ref],c['kinds'],w
                a=dual_fleet.bound(*args,rounds=25)
                y=np.array([a['constant']+sum(a['coef'][k][j] for k,j in enumerate(z)) for z in Z])
                assert np.all(y<=x[:,o]+1e-8)
                u=branch_fleet.solve(*args,nodes=3,rounds=5,labels=1200)
                v=exact_price.solve(*args)
                truth=x[ref,o]
                assert 0<=u['lb']<=truth+1e-7 and truth<=u['ub']+1e-7
                assert v['status']=='OPTIMAL_TOL' and abs(v['ub']-truth)<1.e-6 and v['lb']<=truth+1e-7
                results.append(dict(seed=seed,wind=o,ref=ref,oracle=truth,max_cut_excess=max(y-x[:,o]),
                                    limited_lb=u['lb'],limited_ub=u['ub'],exact_lb=v['lb'],exact_ub=v['ub']))
    save(folder,'crosscheck.csv',results)
    print('crosschecks',len(results),'cuts',len(results)*len(Z),'max pricing error',max(abs(t['exact_ub']-t['oracle']) for t in results))
    # Four separated targets at four different bases. A and B have respective radii 6480 m and 5184 m without wind.
    p=[[0,0],[15000,0],[0,15000],[15000,15000]]
    homes=[[x+100,y] for x,y in p]
    with tempfile.TemporaryDirectory() as tmp:
        exe=compile_dp(tmp,False)
        test=compute(exe,p,homes,[dict(u=0,v=0,p=1)])
        assert (test>=1.e25).all()
        for i in range(4):assert np.any(compute(exe,[p[i]],homes,[dict(u=0,v=0,p=1)])<1.e25)
    print('joint infeasibility 24/24, individually reachable 4/4')
if __name__=='__main__':audit(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
