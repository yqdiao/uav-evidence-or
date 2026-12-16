"""Exercise multiple sorties, asymmetric wind and co-location with a complete arc MIP."""
from fleet_arc import *
from test_frontier import brute
def check():
    for offset in [0,400]:
        c=pf.instance(42,10)
        c.update(n=4,pts=[[4100,0],[0,4100],[-4000,offset],[offset,-3900]],bases=[[0,0]],capacity=[3],
                 winds=[dict(u=-1,v=1,p=.12),dict(u=2,v=0,p=.88)])
        truth=score([brute(c['pts'],c['bases'],[0,0,0],c['kinds'],w) for w in c['winds']],[.12,.88],.9,.5)['value']
        r=solve(c,30)
        assert abs(r['lb']-truth)<1e-6 and abs(r['ub']-truth)<1e-6
        assert all(any(sum(v<0 for v in row)>1 for row in z) for z in r['plans'])
        print('reset match',offset,r['lb'],truth)
if __name__=='__main__':check()
