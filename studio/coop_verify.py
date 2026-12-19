"""Rebuild bound history from baseline cuts, reprice new LB witnesses and replay UB routes."""
from cooperative import checkpoint, pf, Master, tail
from pathlib import Path
import json,sys,csv,math
from frontier_close import reprice

def verify(x):
    c,b,name,digest=checkpoint(x['seed'],x['n'])
    assert pf.canonical_hash(c)==x['sha']
    if 'checksum' in x:assert digest==x['checksum']
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],c['capacity'],p,.9,x['lam'])
    for rows in b:
        i=rows[0]['i'];m.apply(i,rows)
        for o,r in enumerate(rows):
            if i in m.upper:checkroute(c,m.homes[i],o,r)
    def match(t):
        s=m.optimize()
        for k in ('lb','ub'):assert abs(s[k]-t[k])<1e-7
        assert abs(t['gap']-(1-s['lb']/s['ub']))<1e-7
    match(x['trace'][0])
    for t,results in zip(x['trace'][1:],x['updates'],strict=True):
        changed={}
        for j,r in zip(t['jobs'],results,strict=True):
            i,o=j['i'],j['o'];z=m.homes[i]
            assert list(z)==j['z'] and abs(j['q']-tail(m.theta[i] if x['mode'].endswith(('2','3')) and j['role']=='LB' else m.upper[i],p,.9)[o])<1e-9
            if i not in changed:changed[i]=[dict(o=k,lb=m.theta[i,k],ub=m.upper[i][k]) for k in range(len(p))]
            row=changed[i][o]
            if j['role']=='LB':
                w=r['witness']
                if w:
                    u=w['dual'];assert len(u)==c['n']+3 and min(u[-3:])>=0 and abs(sum(u[-3:])-.07)<1e-9
                    v=reprice((c,z,dict(o=o,plan=[],ub=0),w,r['budget']))
                    assert abs(v['lb']-r['lb'])<1e-8
                    row['lb']=v['lb']
                else:assert r['lb']<=row['lb']+1e-8
            else:
                checkroute(c,z,o,r);row['ub']=r['ub']
        for i,rows in changed.items():m.refine(i,rows)
        match(t)
    match(x['policy'])
    cert=m.milp()
    assert abs(cert['value']-x['master']['value'])<1e-7
    pol=x['policy']
    assert tuple(pol['z'])==m.homes[m.optimize()['best']]
    for o in range(len(p)):
        checkroute(c,pol['z'],o,dict(plan=pol['plans'][o],ub=pol['loss'][o]))
        assert abs(pol['loss'][o]-m.upper[m.optimize()['best']][o])<1e-7
    return [x['seed'],x['n'],x['mode'],x['elapsed'],len(x['updates']),x['trace'][0]['gap'],pol['lb'],pol['ub'],pol['gap']]

def checkroute(c,z,o,r):
    assert abs(pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],c['winds'][o],r['plan'])-r['ub'])<1e-7

if __name__=='__main__':
    if not __debug__:raise RuntimeError('no -O')
    if len(sys.argv)>1:
        import gzip
        raw=Path(sys.argv[1]).read_bytes()
        print(verify(json.loads(gzip.decompress(raw) if raw[:2]==bytes([31,139]) else raw)))
    else:
        folder=Path(__file__).parent
        rows=[]
        for f in sorted((folder/'runs/coop').glob('*.json')):
            rows.append(verify(json.loads(f.read_bytes())))
            print(f.name,flush=True)
        assert len(rows)==15
        with (folder/'coop_results.csv').open('w') as stream:
            writer=csv.writer(stream,lineterminator='\n')
            writer.writerow('seed n mode seconds rounds initial_gap lb ub gap'.split())
            writer.writerows(rows)
