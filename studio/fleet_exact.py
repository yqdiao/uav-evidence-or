"""Independent fixed-pattern exact integer evaluation on the expanded 10-target grid."""
from pathlib import Path
import tempfile,subprocess,json,itertools,argparse,random
import fleet,pricing,campaign as run,engine,shared_milp
from concurrent.futures import ProcessPoolExecutor
def oracle(bin,pts,bases,winds,zs):
    rows=[]
    for wind in winds:
        t=pricing.physics(pts,range(len(bases)),wind,bases)
        rows.append(' '.join(map(str,[len(pts),len(bases),len(zs),*t.ravel()])))
        rows.extend(' '.join(map(str,[len(z),*z])) for z in zs)
    out=subprocess.run([bin],input='\n'.join(rows)+'\n',text=True,capture_output=True,check=True)
    costs=[list(map(float,line.split())) for line in out.stdout.splitlines()]
    assert len(costs)==len(winds) and all(len(r)==len(zs) for r in costs)
    return [dict(z=z,loss=list(v),lb=list(v),status='VERIFIED') for z,v in zip(zs,zip(*costs))]

def test(bin):
    rng=random.Random(7)
    bases=fleet.candidates()[0]
    for j in range(8):
        m=3+j%2
        pts=[[rng.randint(100,1900),rng.randint(100,1850)] for _ in range(2+j%3)]
        winds=[dict(u=2,v=-2,p=.35),dict(u=-2,v=4,p=.65)]
        zs=list(itertools.combinations(range(m+1),m))
        truth=oracle(bin,pts,bases[:m+1],winds,zs)
        ref=run.choose(truth,winds,.5)
        result=shared_milp.solve(pts,winds,limit=25,bases=bases[:m+1],p=m)
        assert result['status']=='OPTIMAL_TOL' and abs(result['ub']-ref['ub'])<=1e-6
    print('PASS 8 exact multi-aircraft MILP comparisons',flush=True)

def solve(args):
    bin,bases,winds,c=args
    pts=[run.local(g) for g in run.points(c['seed'])[0][:10]]
    zs=[r['z'] for r in c['patterns']]
    rows=oracle(bin,pts,bases,winds,zs)
    for a,b in zip(c['patterns'],rows):
        assert a['z']==b['z']
        assert all(lo-1e-7<=x<=hi+1e-7 for lo,x,hi in zip(a['lb'],b['loss'],a['loss']))
    choices=[]
    for (j,m),r in zip(fleet.DESIGNS,c['designs']):
        subset=sorted([p for p in rows if len(p['z'])==m and max(p['z'])<j],key=lambda p:p['z'])
        decisions=[]
        for p in r['policies']:
            opt=run.choose(subset,winds,p['lam'])
            locked=next(x for x in subset if x['z']==p['z'])
            held=run.risk(locked['loss'],winds,p['lam'])['value']
            decisions.append(dict(opt=opt,z=p['z'],ratio=p['ub']/opt['ub']-1,deployment=held/opt['ub']-1))
        choices.append(dict(j=j,m=m,decisions=decisions))
    return dict(seed=c['seed'],values=[p['loss'] for p in rows],decisions=choices)

def execute(folder=fleet.OUT):
    src=folder/'fleet.json'
    d=json.loads(src.read_bytes())
    winds=json.loads((run.OUT/'training.json').read_bytes())['winds']
    with tempfile.TemporaryDirectory() as tmp:
        bin=Path(tmp)/'fleet'
        subprocess.run(['c++','-O3','-std=c++17',str(Path(__file__).with_name('fleet_oracle.cpp')),'-o',str(bin)],check=True)
        test(bin)
        obj=dict(source_hash=engine.digest(src.read_bytes()),cases=[])
        with ProcessPoolExecutor(max_workers=2) as pool:
            for r in pool.map(solve,[(bin,d['bases'],winds,c) for c in d['cases'] if c['n']==10]):
                obj['cases'].append(r)
                print(r['seed'],len(r['values']),flush=True)
        run.write(folder/'fleet_exact.json',obj)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=fleet.OUT)
    execute(p.parse_args().out)
