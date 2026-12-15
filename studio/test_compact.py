import math, random, itertools
import engine, compact

def test():
    g=random.Random(42);feasible=multisortie=0
    for j in range(30):
        n=2+j%3
        u=g.choice([0,-5,7])
        winds=[dict(u=u,v=1,p=.4),dict(u=2,v=-4,p=.6)]
        pts=[[g.randint(70,2400),g.randint(100,2900)] for _ in range(n)]
        bat=g.choice([12,20,25,32,36,40])
        lam=g.choice([0.,.5])
        values=[]
        for z in itertools.combinations(range(3),2):
            plans=[engine.recourse(z,pts,w,bat) for w in winds]
            if all(plans):values.append(engine.risk(plans,winds,.9,lam)['value'])
        result=compact.solve(pts,winds,seconds=12,battery=bat,lam=lam)
        if not values:
            assert result['status']=='INFEASIBLE',result
        else:
            assert result['status']=='OPTIMAL_TOL' and abs(result['ub']-min(values))<=1e-6,(result,min(values))
            feasible+=1
            multisortie+=int(any(len(d['sorties'])>1 for p in result['best']['plans'] for d in p['drones']))
    print('compact',feasible,30-feasible,'multi',multisortie)
if __name__=='__main__':test()
