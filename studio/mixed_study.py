"""Matched capacity and type interventions. Exact subset DP before and after the cutoff."""
from pathlib import Path
import math,subprocess,json,sys,tempfile,itertools,argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import campaign as run,external_eval as ex,frontier_cds as cds
OUT=cds.OUT
TYPES=((15.,90.,300.),(18.,72.,360.))
CAPS=((1,1,1,1),(1,2,1,2))
def matrix(points,bases,w,kind):
    v,wh,power=TYPES[kind]
    x=np.array(list(points)+list(bases))
    diff=x[None,:,:]-x[:,None,:]
    g=np.array([w['u'],w['v']])
    D=v*v-g@g
    if D<=0:raise ValueError('wind')
    proj=diff@g
    t=(np.sqrt(proj**2+D*(diff**2).sum(axis=-1))-proj)/(60*D)
    return t,.8*wh*60/power
def patterns(kind,cap):
    return [(i,j,k,kind) for i,j,k in itertools.product(range(len(cap)),repeat=3)
        if i<=j and (kind or j<=k) and all((i,j,k).count(b)<=v for b,v in enumerate(cap))]
def oracle(bin,pts,bases,winds,zs):
    lines=[]
    for w in winds:
        lines.append(f'{len(pts)} {len(bases)} {len(zs)}')
        for kind in (0,1):
            t,B=matrix(pts,bases,w,kind)
            lines.append(' '.join(map(str,[B,*t.ravel()])))
        for z in zs:lines.append(' '.join(map(str,z)))
    output=subprocess.run([bin],input='\n'.join(lines)+'\n',text=True,capture_output=True,check=True)
    x=np.array([list(map(float,s.split())) for s in output.stdout.splitlines()])
    assert x.shape==(len(winds),len(zs)) and np.all((x>=0)&(x<1e25))
    return x.T.tolist()
def job(args):
    bin,c,bases,winds,zs=args
    pts=[run.local(g) for g in c['nodes']]
    loss=oracle(bin,pts,bases,winds,zs)
    print(c['seed'],len(winds),len(zs),flush=True)
    return dict(seed=c['seed'],loss=loss)
def compute(out):
    old=json.loads((run.OUT/'training.json').read_bytes())
    bases=json.loads((ex.OUT/'fleet.json').read_bytes())['bases'][:4]
    hold=json.loads((out/'cds.json').read_bytes())['winds']
    zs=sorted(set(z for t in (0,1) for z in patterns(t,CAPS[1])))
    data=dict(bases=bases,types=TYPES,caps=CAPS,patterns=zs)
    with tempfile.TemporaryDirectory() as d:
        bin=Path(d)/'mixed'
        subprocess.run(['c++','-std=c++17','-O3',str(Path(__file__).with_name('mixed_dp.cpp')),'-o',str(bin)],check=True)
        with ProcessPoolExecutor(max_workers=3) as pool:
            for name,wind in [('training',old['winds']),('test',hold)]:
                data[name]=list(pool.map(job,[(bin,c,bases,wind,zs) for c in old['cases'] if c['n']==10]))
                run.write(out/'mixed.json',data)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    compute(a.parse_args().out)
