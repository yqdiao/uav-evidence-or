"""Check block-weighted tails using sorted unweighted samples with repeated hours."""
from pathlib import Path
import csv,itertools,json,math
from collections import Counter

def verify(folder):
    if not __debug__:raise RuntimeError('assertions required')
    read=lambda name:json.loads((folder/(name+'.json')).read_bytes())
    x,f,h,s=map(read,['external','fleet','fleet_hold','summary'])
    ids=[r['sid'] for r in x['storms']]
    blocks=[[j for j,w in enumerate(x['winds']) if w['sid']==sid] for sid in ids]
    assert all(len(ix)==25 for ix in blocks)
    with (folder/'storm_blocks.csv').open(encoding='utf-8-sig') as file:
        rows=list(csv.DictReader(file))
    weights=Counter(tuple(u.count(k) for k in range(5)) for u in itertools.product(range(5),repeat=5))
    assert len(rows)==792 and len(weights)==126 and sum(weights.values())==3125
    def tail(x):
        v=sorted(x,reverse=True)
        k,mod=divmod(len(v),10)
        return (sum(v[:k])+mod/10*v[k])/(k+mod/10)
    for index,rec in enumerate(s['blocks']):
        data=[r for r in rows if (r['experiment'],int(r['j']),int(r['m']))==(rec['experiment'],rec['j'],rec['m'])]
        assert len(data)==132
        plans=[]
        for a,b,c in zip(x['cases'],f['cases'],h['cases']):
            z=a['policies'] if not index else [p['z'] for p in b['designs'][index-1]['policies']]
            options=(c if index else a)['plans']
            plans.append(tuple(next(p['loss'] for p in options if p['z']==v) for v in z))
        observed=[];omit=[];draw=[];got=Counter()
        for r in data:
            counts=tuple(int(r[k]) for k in ids)
            sample=[j for k,q in enumerate(counts) for _ in range(q) for j in blocks[k]]
            v=sum(tail(y[i] for i in sample)-tail(x[i] for i in sample) for x,y in plans if x!=y)/len(plans)
            assert abs(v-float(r['delta_cvar']))<1e-10
            if r['omitted']=='none':
                assert counts==(1,)*5
                observed.append(v)
            elif r['omitted']=='resample':
                got[counts]+=int(r['multiplicity'])
                draw.extend([v]*int(r['multiplicity']))
            else:
                assert counts==tuple(int(k!=r['omitted']) for k in ids)
                omit.append(v)
        assert got==weights and len(observed)==1 and len(omit)==5
        draw.sort()
        for name,v in [('observed',observed[0]),('omit_min',min(omit)),('omit_max',max(omit)),
                    ('lo',draw[math.ceil(.025*len(draw))-1]),('hi',draw[math.ceil(.975*len(draw))-1])]:
            assert abs(rec[name]-v)<1e-10
        assert rec['below']==sum(v< -1e-8 for v in draw) and rec['above']==sum(v>1e-8 for v in draw)
    return len(rows)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'extension')
    print('Verified storm-block rows',verify(p.parse_args().out))
