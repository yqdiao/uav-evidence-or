"""Reoptimize finite master at fixed p using final scenario bounds for every deployment."""
from paper6_exact import *
from field_data import load_case
from parallel_risk import holdjob
def main(folder):
    folder.mkdir(parents=True,exist_ok=True)
    rows=[];cases={}
    for n in [20,30,50,100]:
        phases=['transfer','shuffle']
        if n!=20:phases.extend(['focus','exhaust' if n==30 else 'active'])
        if n>=50:phases.append('tail')
        if n==100:phases.extend(['close','last','repair','ray'])
        for seed in run.SEEDS:
            c,rec,m=load_case(HERE/'advances',seed,n,phases)
            cases[n,seed]=c
            assert m.homes==Z and len(m.upper)==24
            for p in [2,3,0]:
                ix=[i for i,z in enumerate(Z) if not p or len(set(z))==p]
                for lam in (0.,.5):
                    ub,j=min((metric(m.upper[i],c['winds'],lam)['value'],i) for i in ix)
                    lb=min(metric(m.theta[i],c['winds'],lam)['value'] for i in ix)
                    assert lb<=ub+1e-7
                    q=metric(m.upper[j],c['winds'],lam)
                    rows.append(dict(seed=seed,n=n,p=p,lam=lam,layout=j,ub=ub,lb=lb,mean=q['mean'],tail=q['cvar']))
    save(folder,'large_freeze.csv',rows)
    winds=json.loads((HERE/'frontier/cds.json').read_text())['winds']
    reuse={}
    for r in rows:
        n,seed,j=(r[k] for k in ('n','seed','layout'))
        k=n,seed,j
        if k not in reuse:
            print('eval',k,flush=True)
            loss=[holdjob((cases[n,seed],Z[j],w,i))['ub'] for i,w in enumerate(winds)]
            reuse[k]=metric(loss,winds,0.)
        r.update(held_mean=reuse[k]['mean'],held_tail=reuse[k]['cvar'])
    save(folder,'large_fixed.csv',rows)
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
