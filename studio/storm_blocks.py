"""Paired storm-block sensitivity, retaining all hours and the boundary mass of CVaR."""
import itertools,math,json
from pathlib import Path
import numpy as np
from report import table

def resample(folder):
    def read(k):return json.loads((folder/(k+'.json')).read_bytes())
    x,f,h=map(read,['external','fleet','fleet_hold'])
    ids=[s['sid'] for s in x['storms']]
    assert len(ids)==5 and len(x['winds'])==125 and all(s['kept']==25 for s in x['storms'])
    # Enumerating the 5^5 ordered draws gives 126 distinct count patterns.
    counts=np.array([c for c in itertools.product(range(6),repeat=5) if sum(c)==5],dtype=int)
    frequencies=np.array([120//math.prod(math.factorial(int(i)) for i in c) for c in counts])
    assert frequencies.sum()==3125 and len(counts)==126
    blocks=np.vstack([np.ones((1,5)),1-np.eye(5),counts])
    mass=blocks[:,[ids.index(w['sid']) for w in x['winds']]]
    mass/=mass.sum(axis=1)[:,None]
    def tails(loss):
        values=np.array(loss)
        order=np.argsort(-values)
        cum=np.minimum(.1,np.cumsum(mass[:,order],axis=1))
        weights=np.diff(cum,axis=1,prepend=0.)/.1
        return (weights*values[order]).sum(axis=1)
    rows=[];overview=[]
    for index in range(6):
        diffs=[]
        for c,a,b in zip(x['cases'],f['cases'],h['cases']):
            if index:
                d=a['designs'][index-1]
                z=[p['z'] for p in d['policies']]
                plans=b['plans'];j,m=d['j'],d['m']
            else:
                z=c['policies'];plans=c['plans'];j,m=3,2
            r,s=[next(p for p in plans if p['z']==q) for q in z]
            delta=tails(s['loss'])-tails(r['loss'])
            assert abs(delta[0]-(s['scores']['pool']['cvar']-r['scores']['pool']['cvar']))<1e-10
            diffs.append(delta)
        assert len(diffs)==25
        avg=np.mean(diffs,axis=0)
        expanded=np.repeat(avg[6:],frequencies)
        meta=dict(experiment='fleet' if index else 'original',j=j,m=m)
        lo,hi=np.quantile(expanded,[.025,.975],method='inverted_cdf')
        overview.append(dict(**meta,observed=float(avg[0]),lo=float(lo),hi=float(hi),
             omit_min=float(avg[1:6].min()),omit_max=float(avg[1:6].max()),
             below=int((expanded< -1e-8).sum()),above=int((expanded>1e-8).sum()),total=len(expanded)))
        for i,v in enumerate(avg):
            rows.append(dict(**meta,omitted='none' if i==0 else ids[i-1] if i<=5 else 'resample',
              multiplicity=int(frequencies[i-6]) if i>=6 else 1,**dict(zip(ids,map(int,blocks[i]))),delta_cvar=float(v)))
    table(folder,'storm_blocks',rows)
    return overview
