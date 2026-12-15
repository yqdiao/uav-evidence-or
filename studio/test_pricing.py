"""Oracle tests. Includes insufficient batteries and identical coordinates."""
import math, itertools, random, json
import engine
from pricing import Search, BASES

def test():
    rng=random.Random(314159)
    n_ok=n_bad=n_closed=n_relax=0
    for n in (1,2,3,4,5):
        for j in range(30 if n<5 else 12):
            xy=[[rng.randrange(100,2600),rng.randrange(100,3100)] for _ in range(n)]
            if j==1:xy[0]=BASES[0]
            if j==2:xy[-1]=xy[0]
            if j==3:xy=[[1,1]]*n
            z=tuple(rng.randrange(3) for _ in range(2))
            u=rng.uniform(-math.pi,math.pi);v=rng.choice([0,6,9.99999,10])
            w=dict(u=v*math.cos(u),v=v*math.sin(u))
            battery=rng.choice([15,29,65,90])
            oracle=engine.recourse(z,xy,w,battery)
            a=Search(xy,z,w,battery).solve(nodes=65,iterations=100)
            b=Search(xy,z,w,battery).solve(nodes=3,iterations=3,exact_max=0)
            if oracle is None:
                assert b['status']==a['status']=='INFEASIBLE'
                n_bad+=1
                continue
            n_ok+=1
            cost=oracle['loss']
            for r in (a,b):
                assert r['lb']<=cost+1.e-7<=r['ub']+2.e-7,(r,cost)
                assert r['ub']<=r['seed_loss']+1e-8
                if r['status']=='OPTIMAL_TOL':assert abs(cost-r['ub'])<1.e-6
            assert a['status']=='OPTIMAL_TOL',(z,xy,a,cost)
            n_closed+=1
            n_relax+=int(b['stats']['added']>0)
    print(dict(feasible=n_ok,infeasible=n_bad,closed=n_closed,heuristic_priced=n_relax))
if __name__=='__main__':test()
