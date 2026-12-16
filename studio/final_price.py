"""Repeated local dual optimization for ambitious coverage cuts."""
from bundle_price import *
def lift(job):
    c,z,i,r,steps,budget=job
    n=c['n'];a=r['affine'];center=a['dual']
    k0={20:1.12,30:1.065,50:1.012,100:1.003}[n]
    if r.get('witness'):center=r['witness']['dual']
    alt=dict(a,dual=[v*(k0/1.06 if n<100 else k0/1.005) for v in center[:n]]+center[n:])
    v=generate((c,z,i,dict(r,affine=alt),steps,budget))
    if n>=50:
        w=c['winds'][r['o']]
        mat=np.ascontiguousarray([pf.mix.matrix(c['pts'],[c['bases'][j] for j in z],w,h)[0] for h in c['kinds']])
        ok=np.ascontiguousarray([t[n+k,:n]+t[:n,n+k]<=b+1e-9 for k,(t,b) in enumerate(zip(mat,[14.4,14.4,9.6]))],dtype='uint8')
        du=np.zeros(n+3)
        bound=bf.compiler().lower_mixed(n,3,mat.ctypes.data,ok.ctypes.data,240,r['ub'],du.ctypes.data)
        if bound-1.e-7>v['lb']:
            v.update(lb=bound-1.e-7,walk=du.tolist(),witness=None)
    if v['lb']>r['ub']+1.e-7:raise ArithmeticError('lift')
    return v
def finish(folder,workers,sizes):
    with pf.pool(workers) as pool:
        for n in sizes:
            for seed in run.SEEDS:
                tic=time.monotonic()
                key=f'1_{seed}_{n}.json';dest=folder/('d'+key)
                if dest.exists():continue
                x,h,t,b=[read(folder/(k+key)) for k in 'fptb']
                steps,budget={20:(20,9000),30:(11,6000),50:(5,2800),100:(3,1200)}[n]
                extra=[];seen=set()
                original={g[0]['i']:g for g in x['batches']}
                for a in h['extra']+t['extra']+b['extra']:
                    i=a['i']
                    original[i]=[dict(v,**u) for v,u in zip(original[i],a['rows'],strict=True)]
                m=integrate(x,h['extra']+t['extra']+b['extra'])
                for it in range({20:14,30:10,50:7,100:5}[n]):
                    i=min((i for i in m.upper if i not in seen),key=lambda j:pf.score(m.theta[j],m.p,*m.risk)['value'])
                    seen.add(i)
                    rows=list(pool.map(lift,[(x['instance'],x['homes'][i],i,r,steps,budget) for r in original[i]]))
                    m.refine(i,rows)
                    extra.append(dict(i=i,rows=rows))
                s=m.optimize();elapsed=time.monotonic()-tic
                run.write(dest,dict(sha=x['sha'],steps=steps,budget=budget,extra=extra,result=s,seconds=elapsed))
                print(seed,n,round(1-s['lb']/s['ub'],6),round(elapsed,1),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--workers',type=int,default=4)
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100])
    a=p.parse_args();finish(a.out,a.workers,a.sizes)
