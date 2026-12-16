"""Create tables with matched keys and explicit missing incumbents."""
from verify_advances import *
from statistics import mean
def report(folder=OUT):
    cases=read(folder/'frozen.json')['cases']
    before={(int(a['n']),int(a['seed'])):a for a in csvrows(pf.OUT,'bounds')}
    rows=[];summary=[];times=[];pairs=[];prices=[];ablation=[]
    for a in cases:
        n,seed=a['n'],a['seed'];b=before[n,seed];r=a['policies'][1]
        assert r['ub']<=float(b['ub'])+1e-7 and r['lb']>=float(b['lb'])-1e-7
        rows.append(dict(n=n,seed=seed,sha=a['sha'],old_lb=b['lb'],old_ub=b['ub'],old_gap=b['gap'],
            **{k:r[k] for k in ['lb','ub','gap','possible','mean','cvar']},home=' '.join('B'+str(i+1) for i in r['z'])))
        sample={}
        for method in ['full','plain','point','milp']+(['warm','mipstart'] if seed==42 else []):
            d=read(folder/f'race_{method}_{seed}_{n}.json')
            assert d['sha']==a['sha']
            tr=d.get('trace',[])
            v=dict(n=n,seed=seed,method=method,seconds=d['seconds'],threads=d['threads'],status=d['status'],
                lb=d['lb'],ub=d['ub'],gap=pr.gap(d) if d['ub'] is not None else None,wall=d['wall'],valid_time=d.get('end'),
                batches=len(tr),pricing_batches=sum(t['stage']%2 for t in tr),start=d.get('initial'),
                first_batch=tr[0]['end'] if tr else None,sha=d['sha'])
            times.append(v);sample[method]=v
        for m in ('point','plain'):
            pairs.append(dict(n=n,seed=seed,without=m,gap_gain=sample[m]['gap']-sample['full']['gap'],
                  lb_gain=sample['full']['lb']-sample[m]['lb'],ub_gain=sample[m]['ub']-sample['full']['ub'],
                  priced=bool(sample['full']['pricing_batches'] and sample[m]['pricing_batches'])))
    raw=csvrows(folder,'pricing_pairs');timed=csvrows(folder,'labels')
    for n in [20,30,50,100]:
        sub=[a for a in rows if a['n']==n];g=[a['gap'] for a in sub];limit=.05 if n<50 else .10
        summary.append(dict(n=n,old_gap=mean(float(a['old_gap']) for a in sub),gap=mean(g),min_gap=min(g),max_gap=max(g),
                            target=limit,below=sum(x<limit for x in g),seeds=len(g)))
        for m in ['full','point','plain','milp','warm','mipstart']:
            s=[a for a in times if a['n']==n and a['method']==m]
            feasible=[a for a in s if a['ub']!=None]
            ablation.append(dict(n=n,method=m,count=len(s),feasible=len(feasible),seconds=s[0]['seconds'],
                mean_lb=mean(a['lb'] for a in s),mean_ub=mean(a['ub'] for a in feasible) if feasible else None,
                mean_gap=mean(a['gap'] for a in feasible) if feasible else None,pricing_batches=sum(a['pricing_batches'] for a in s)))
        for h in (0,1):
            label='pruned' if h else 'plain'
            a=[x for x in raw if int(x['n'])==n]
            b=[x for x in timed if int(x['dominance'])==h and int(x['n'])==n]
            prices.append(dict(n=n,dominance=h,pairs=len(a),fixed_closed=sum(int(x[label+'_done']) for x in a),
                fixed_labels=sum(int(x[label+'_n']) for x in a),seconds=sum(float(x['seconds']) for x in b),
                timed_calls=sum(int(x['calls']) for x in b),timed_closed=sum(int(x['closed']) for x in b)))
    for k,x in [('bounds',rows),('means',summary),('timing',times),('paired',pairs),('methods',ablation),('dominance',prices)]:table(folder,k,x)
    print(*summary,sep='\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);report(p.parse_args().out)
