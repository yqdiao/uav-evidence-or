"""Fixed-dual paired pricing with identical suffix relaxation, time cap and search order."""
import time,ctypes,statistics
from boost import *
from report import table

def one(inputs,lim,enabled):
    mat,b,u,ok,x,a=inputs
    n=len(ok);out=np.zeros(n,dtype='int32');v=np.zeros(3)
    done=bf.compiler('labels').price(n,lim if enabled else -lim,mat.ctypes.data,u.ctypes.data,
                                    ok.ctypes.data,b,a,out.ctypes.data,v.ctypes.data)
    return float(v[0]),float(v[1]),int(v[2]),int(done)

def compare(folder=OUT,seconds=.5):
    bf.compiler('labels');results=[];raw=[]
    for n in [20,30,50,100]:
        for j,seed in enumerate(run.SEEDS):
            c,rec,m=inputs(folder,seed,n)
            i=m.optimize()['master'];z=m.homes[i];cases=[]
            for r in rec[i]:
                w=c['winds'][r['o']]
                for k,h in enumerate(z):
                    mat,b=pf.mix.matrix(c['pts'],[c['bases'][h]],w,c['kinds'][k])
                    ok=np.ascontiguousarray(mat[n,:n]+mat[:n,n]<=b+1e-9,dtype='uint8')
                    cases.append((np.ascontiguousarray(mat),b,np.array(r['u'][:n])*1.06,ok,k,.015+r['u'][n+k]))
            for enabled in [j%2,1-j%2]:
                tic=time.monotonic();values=[]
                while len(values)<10000:
                    row=one(cases[len(values)%len(cases)],4500,enabled)
                    elapsed=time.monotonic()-tic
                    if elapsed>seconds:break
                    values.append(row)
                results.append(dict(seed=seed,n=n,dominance=enabled,seconds=seconds,calls=len(values),closed=sum(v[3] for v in values),labels=sum(v[2] for v in values)))
            for ix,t in enumerate(cases):
                x,y=one(t,4500,0),one(t,4500,1)
                assert x[1]<=y[0]+1.e-7 and y[1]<=x[0]+1.e-7
                raw.append(dict(n=n,seed=seed,i=i,o=ix//3,k=ix%3,plain=x[1],pruned=y[1],plain_n=x[2],pruned_n=y[2],plain_done=x[3],pruned_done=y[3]))
            print('labels',seed,n,flush=True)
    table(folder,'labels',results);table(folder,'pricing_pairs',raw)
if __name__=='__main__':compare()
