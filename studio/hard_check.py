"""Repeat every successful threshold proof of the two targeted runs."""
from paper6_extra import *
import json,itertools

def replay(seed):
    x=read(OUT/f'long_{seed}_30.json.gz')
    c=x['instance'];m,plans,wit=state(x)
    for b in read(OUT/f'extra_{seed}_30.json.gz')['blocks']:
        i=b['i'];m.refine(i,b['rows'])
        for r in b['rows']:plans[i,r['o']]=r['plan']
    data=json.loads((OUT.parent/'factorial'/f'hard_{seed}.json').read_bytes())
    assert x['sha']==data['sha']
    def match(v):
        for k in ('lb','ub'):close(m.optimize()[k],v[k])
    match(data['before'])
    for i,trials in itertools.groupby(data['trials'],lambda a:a['i']):
        assert i==m.optimize()['master']
        rows=[dict(o=o,lb=float(m.theta[i,o]),ub=m.upper[i][o]) for o in range(30)]
        for item in trials:
            t=item['trial'];o=item['o'];r=rows[o]
            if not t['done']:
                assert 'lb' not in t
                continue
            w=wit[i,o][1]
            args=c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o]
            v=join(args,w['dual'],w['low'],t['target'],t['limit'],True)
            assert v==t and v['done']
            r['lb']=max(r['lb'],t['lb'])
            if t.get('ub',r['ub'])<r['ub']:plans[i,o]=t['plan'];r['ub']=t['ub']
        m.refine(i,rows)
    match(data['after']);m.milp()
    for i in m.upper:
        for o in range(30):close(pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],plans[i,o]),m.upper[i][o])
    print('replayed',seed,gap(m.optimize()),flush=True)
if __name__=='__main__':
    import sys
    for seed in sys.argv[1:] or [4253,6827]:replay(int(seed))
