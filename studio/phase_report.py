"""Verify every new witness and route before adding a trajectory to the paired analysis."""
from phase_run import ROOT,NEW,SIZES,MODES,case,pf,read
from coop_verify import verify
from statistics import mean,median
import csv,hashlib,json,time,sys
from pathlib import Path
CACHE=ROOT.parent/'runs'/'phase_check'
TIMES=(15,60,300)
def audit(f):
    sha=hashlib.sha256(f.read_bytes()).hexdigest()
    flag=CACHE/(sha+'.json')
    if flag.exists():return json.loads(flag.read_bytes())
    x=read(f);verify(x)
    s,n,m,k=x['seed'],x['n'],x['mode'],x['repeat']
    assert x['sha']==pf.canonical_hash(case(n,s))
    assert f.name==f'run_{s}_{n}_{k}_{m}.json.gz'
    assert x['limit']==300 and x['alpha']==.9 and x['lam']==.5
    tr=x['trace'];counts=0
    for a,b,batch in zip(tr[:-1],tr[1:],x['updates'],strict=True):
        assert a['t']<=b['t'] and b['lb']>=a['lb']-1e-8 and b['ub']<=a['ub']+1e-8
        for j,r in zip(b['jobs'],batch,strict=True):
            if j['role']=='LB':
                cap,start=(240000,6000) if m in ('price3','both3') else (80000,3000)
                assert r['budget']==min(cap,start*(1+j['visit'])**2)
                counts+=int(bool(r['witness']))
    output=[]
    for t in TIMES:
        trace=[a for a in tr if a['t']<=t];last=trace[-1]
        jobs=[j for a in trace for j in a['jobs']]
        target=.05 if n<=30 else .1
        area=sum(a['gap']*(b['t']-a['t']) for a,b in zip(trace,trace[1:]+[dict(t=t)]))/t
        output.append(dict(seed=s,n=n,mode=m,repeat=k,budget=t,sha=x['sha'],file_sha=sha,base_sha=x['checksum'],
            start_lb=tr[0]['lb'],start_ub=tr[0]['ub'],lb=last['lb'],ub=last['ub'],gap=last['gap'],area=area,
            hit=int(last['gap']<target),last_commit=last['t'],rounds=len(trace)-1,pricing=sum(j['role']=='LB' for j in jobs),
            routes=sum(j['role']=='UB' for j in jobs),witnesses_full_run=counts,
            route_phase=sum(a['jobs'][0]['phase']=='routes' for a in trace[1:]),
            pricing_phase=sum(a['jobs'][0]['phase']=='pricing' for a in trace[1:])))
    flag.write_text(json.dumps(output))
    return output
def write(name,rows):
    tmp=ROOT/(name+'.tmp')
    with tmp.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    tmp.replace(ROOT/name)
def report(rows):
    assert len(rows)==288
    d={(r['seed'],r['n'],r['mode'],r['repeat'],r['budget']):r for r in rows}
    assert len(d)==288
    summary=[];effects=[]
    for n in [0,*SIZES]:
        for t in TIMES:
            keys=[(s,z,k) for s in NEW for z in SIZES if n in (0,z) for k in (1,2)]
            groups=[[d[s,z,m,k,t] for s,z,k in keys] for m in MODES]
            for a in zip(*groups,strict=True):
                assert len({(x['sha'],x['base_sha'],x['start_lb'],x['start_ub']) for x in a})==1
            for m,g in zip(MODES,groups):
                summary.append(dict(n=n,budget=t,mode=m,runs=len(g),hits=sum(r['hit'] for r in g),
                    **{key:mean(r[key] for r in g) for key in ('gap','lb','ub','area','pricing','routes')},
                    repeat_diff_pp=100*mean(abs(x['gap']-y['gap']) for x,y in zip(g[::2],g[1::2]))))
            for i,j in [(0,1),(0,2),(0,3),(1,3),(2,3)]:
                pairs=list(zip(groups[i],groups[j]))
                v=[100*(a['gap']-b['gap']) for a,b in pairs]
                avg=[(x+y)/2 for x,y in zip(v[::2],v[1::2])]
                effects.append(dict(n=n,budget=t,base=MODES[i],new=MODES[j],gap_pp=mean(avg),median_pp=median(avg),
                    wins=sum(x>1e-6 for x in avg),losses=sum(x< -1e-6 for x in avg),
                    lb_pp=mean(50*(b['lb']-a['lb'])*(1/b['ub']+1/a['ub']) for a,b in pairs),
                    ub_pp=mean(50*(a['lb']+b['lb'])*(1/b['ub']-1/a['ub']) for a,b in pairs)))
    write('results.csv',rows);write('summary.csv',summary);write('effects.csv',effects)
    print([(r['mode'],r['budget'],round(100*r['gap'],4),r['hits']) for r in summary if r['n']==0],flush=True)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    CACHE.mkdir(parents=True,exist_ok=True)
    while True:
        rows=[]
        for f in sorted(ROOT.glob('run_*.json.gz')):rows.extend(audit(f))
        print('verified',len(rows)//3,flush=True)
        if len(rows)==288:report(rows);break
        if '--watch' not in sys.argv:raise RuntimeError('incomplete experiment')
        time.sleep(20)
