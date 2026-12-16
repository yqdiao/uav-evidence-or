"""Common postprocessing for a live LBBD master with an arbitrary risk setting."""
import time
from time_price import price
from bundle_price import generate
from final_price import lift
from mixed_master import score

def continue_master(x,m,pool):
    c=x['instance'];n=c['n']
    if n not in [20,30,50,100] or c['kinds']!=[0,0,1]:
        raise ValueError('extended presets require the AAB study grid')
    records={b[0]['i']:b for b in x['batches']}
    ids=[h['i'] for h in x['extra']]
    for h in x['extra']:records[h['i']]=h['rows']
    x['passes']=[]
    for fn,rounds,opts in [
        (price,len(ids),({20:100000,30:25000,50:4500,100:850}[n],)),
        (generate,8 if n<=30 else 4,{20:(15,3500),30:(10,1800),50:(3,1200),100:(4,750)}[n]),
        (lift,{20:14,30:10,50:7,100:5}[n],{20:(20,9000),30:(11,6000),50:(5,2800),100:(3,1200)}[n])]:
        start=time.monotonic();seen=set();extra=[]
        for j in range(min(rounds,len(m.upper))):
            i=ids[j] if fn==price else min((i for i in m.upper if i not in seen),key=lambda k:score(m.theta[k],m.p,*m.risk)['value'])
            seen.add(i)
            rows=list(pool.map(fn,[(c,x['homes'][i],i,r,*opts) for r in records[i]]))
            m.refine(i,rows)
            records[i]=[dict(v,**r) for v,r in zip(records[i],rows,strict=True)]
            extra.append(dict(i=i,rows=rows))
        x['passes'].append(dict(name=fn.__name__,extra=extra,result=m.optimize(),seconds=time.monotonic()-start))
