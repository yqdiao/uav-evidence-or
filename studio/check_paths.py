"""Replay bound updates at each round, and verify every accepted route against wind."""
from factorial import ROOT,checkpoint,pf,Master
import gzip,json,math,sys,hashlib
def replay(path):
    x=json.loads(gzip.decompress(path.read_bytes()))
    c,b,name,digest=checkpoint(x['seed'],x['n'])
    assert digest==x['checksum'] and pf.canonical_hash(c)==x['sha']
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],c['capacity'],p,.9,.5)
    for batch in b:
        i=batch[0]['i'];m.apply(i,batch)
        for o,r in enumerate(batch):
            assert abs(pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],r['plan'])-r['ub'])<1e-7
    from mixed_master import score
    l=[score(v,p,*m.risk)['value'] for v in m.theta]
    u=[score(m.upper[i],p,*m.risk)['value'] for i in range(len(l))]
    for step,proof in zip(x['trace'][1:],x['updates'],strict=True):
        ids=set()
        for j,r in zip(step['jobs'],proof,strict=True):
            i,o=j['i'],j['o'];ids.add(i)
            if j['role']=='LB':
                m.theta[i,o]=max(m.theta[i,o],r['lb']-1.e-9)
            else:
                v=pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],r['plan'])
                assert abs(v-r['ub'])<1.e-7
                m.upper[i][o]=min(m.upper[i][o],v)
            assert m.theta[i,o]<=m.upper[i][o]+1.e-7
        for i in ids:
            l[i]=score(m.theta[i],p,*m.risk)['value']
            u[i]=score(m.upper[i],p,*m.risk)['value']
        assert abs(min(l)-step['lb'])<1e-7 and abs(min(u)-step['ub'])<1e-7
    assert abs(m.milp()['value']-x['policy']['lb'])<1e-6
if __name__=='__main__':
    assert __debug__
    for path in sorted(ROOT.glob('*-*.json.gz')):
        marker=ROOT.parent/'runs'/('checked-'+path.name)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if not marker.exists() or marker.read_text()!=sha:
            replay(path)
            marker.write_text(sha)
    print('checked',len(list((ROOT.parent/'runs').glob('checked-*.json.gz'))))
