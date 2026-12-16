from join_price import *
from test_frontier import brute
import random
def test():
    rng=random.Random(2317);cnt=0
    for it in range(30):
        n=3+it%3
        c=pf.instance(42,10);w=c['winds'][it]
        pts=[[rng.randint(-2300,3300),rng.randint(-1200,3400)] for i in range(n)]
        args=pts,c['bases'],[1,1,2],c['kinds'],w
        v=brute(*args)
        if not math.isfinite(v):continue
        u=[rng.uniform(-.03,.12) for i in range(n)]+[.02,.02,.03];low=[]
        for k,j in enumerate(args[2]):
            t,B=pf.mix.matrix(pts,[c['bases'][j]],w,c['kinds'][k])
            p,val,lo,done,vis=bf.price(t,u[:n],np.ones(n),B,.015+u[n+k],100000,'labels')
            assert done
            low.append(lo)
        for flag in (False, True):
            interrupted=join(args,u,low,v*2+10,1,flag)
            assert not interrupted["done"] and "lb" not in interrupted
        for ratio,flag in [(.93,True),(1.05,True),(.93,False),(1.05,False)]:
            a=join(args,u,low,v*ratio,100000,flag)
            assert a['done'] and abs(a['lb']+1.e-7-min(v*ratio,v))<1e-7
            if ratio>1:assert abs(a['ub']-v)<1e-7
            cnt+=1
    assert cnt>=40
    print('PASS sublevel',cnt)
if __name__=='__main__':test()
