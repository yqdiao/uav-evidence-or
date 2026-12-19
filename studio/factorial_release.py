"""Fail closed on incomplete or unverified runs. Report paired contributions in pp."""
import csv, gzip, hashlib, json
from statistics import mean, median
from factorial import ROOT, SEEDS2, SIZES, MODES2
from factorial_report import write

def release():
    if not __debug__: raise RuntimeError("enable assertions")
    modes=MODES2
    audit=[]
    times=[15,60,300]
    runs=ROOT.parent/'runs'
    records=list(csv.DictReader((ROOT/'results.csv').open()))
    rows={(int(r['seed']),int(r['n']),r['mode'],int(r['budget'])):r for r in records}
    assert len(records)==len(rows)==480
    effects=[]
    for seed in SEEDS2:
        for n in SIZES:
            starts=set()
            for mode in modes:
                name=f'{seed}-{n}-{mode}.json.gz'
                blob=(ROOT/name).read_bytes()
                digest=hashlib.sha256(blob).hexdigest()
                assert (runs/('checked-'+name)).read_text()==digest
                sha,count=(runs/('priced-'+name)).read_text().split()
                assert sha==digest
                x=json.loads(gzip.decompress(blob))
                assert (seed,n,mode,300,.9,.5)==tuple(x[k] for k in ('seed','n','mode','limit','alpha','lam'))
                starts.add((x['sha'],x['checksum'],x['trace'][0]['lb'],x['trace'][0]['ub']))
                assert sum(bool(r.get('witness')) for batch in x['updates'] for r in batch)==int(count)
                for t in times:
                    r=rows[seed,n,mode,t]
                    trace=[p for p in x['trace'] if p['t']<=t]
                    assert len(trace)==int(r['rounds'])+1 and x['sha']==r['sha']
                    assert all(abs(float(r[k])-trace[-1][k])<1e-9 for k in ('lb','ub','gap'))
                audit.append(dict(file=name,sha256=digest,checkpoint_sha256=x['checksum'],rounds=len(x['updates']),
                    pricing_witnesses=count,route_jobs=sum(j['role']=='UB' for p in x['trace'] for j in p['jobs']),
                    pricing_jobs=sum(j['role']=='LB' for p in x['trace'] for j in p['jobs']),elapsed=x['elapsed']))
            assert len(starts)==1
            for t in times:
                r=[rows[seed,n,m,t] for m in modes]
                a,b=r[0],r[3]
                l,u,L,U=map(float,(a['lb'],a['ub'],b['lb'],b['ub']))
                dl=50*(L-l)*(1/u+1/U)
                du=50*(L+l)*(1/U-1/u)
                gap=[100*float(v['gap']) for v in r]
                assert abs(dl+du-gap[0]+gap[3])<1e-7
                effects.append(dict(seed=seed,n=n,budget=t,lb_pp=dl,ub_pp=du,total_pp=dl+du,
                    interaction_pp=(gap[1]-gap[3])-(gap[0]-gap[2])))
    write('audit.csv',audit)
    write('effects.csv',effects)
    print('verified',len(audit),'witnesses',sum(int(r['pricing_witnesses']) for r in audit))
    for t in times:
        sub=[r for r in effects if r['budget']==t]
        print(t,{k:round(mean(r[k] for r in sub),5) for k in ('lb_pp','ub_pp','total_pp','interaction_pp')})
if __name__=='__main__':release()
