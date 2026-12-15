"""Exact independent small-instance checks, fixed-home including duplicates and recharges."""
from pathlib import Path
import json,itertools,random,math
import engine,pricing,strong,campaign as run

def check():
    g=random.Random(73285)
    ntest=0;bind=0
    for n in range(1,7):
        for j in range(32 if n<=5 else 8):
            pts=[[g.randint(-250,2750),g.randint(-100,3100)] for i in range(n)]
            if j%8==0:pts[-1]=pts[0]
            angle=g.uniform(0,6.283)
            speed=g.choice([0,4,7,10])
            w=dict(u=math.cos(angle)*speed,v=math.sin(angle)*speed)
            z=[g.randrange(3),g.randrange(3)]
            b=g.choice([20,30,40,90])
            ref=engine.recourse(z,pts,w,b)
            if ref:
                t=pricing.physics(pts,z,w)
                for val in (strong.certified(t),strong.walk(t,2,ref['loss'],90,.16*b)):
                    assert 0<=val<=ref['loss']+1.e-8,(n,z,val,ref['loss'])
                ntest+=1
                bind+=int(any(len(d['sorties'])>1 for d in ref['drones']))
    print('PASS',ntest,'feasible random cases,',bind,'multi-sortie',flush=True)
    dp=json.loads((run.OUT/'exact_ten.json').read_bytes())
    old=json.loads((run.OUT/'training.json').read_bytes())
    count=0
    for a in dp['cases']:
        pts=[run.local(i) for i in run.points(a['seed'])[0][:10]]
        for p in a['patterns']:
            for w,cost in zip(old['winds'],p['loss']):
                t=pricing.physics(pts,p['z'],w)
                assert max(strong.certified(t),strong.walk(t,2,cost,120))<=cost+1e-8
                count+=1
    print('PASS',count,'exact 10-target scenario comparisons')
if __name__=='__main__':check()
