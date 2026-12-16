"""Tabulate and check experiment cells for section 6, without accessing an LLM."""
from paper6_exact import *
from paper6_timing import METHODS,S
from statistics import mean
def summarize(folder,partial=False):
    def rows(f):return list(csv.DictReader((folder/f).open()))
    stress=rows('stress.csv')
    assert len(stress)==20
    for f in (1,.6,.4,.25):
        a=[r for r in stress if float(r['battery_factor'])==f]
        print('battery',f,[sum(int(r[k]) for r in a) for k in ('feasible','one_sortie','feasible_pairs','multi_only_pairs')],sum(not r['single_best'] for r in a))
    for f in ['fixed.csv','large_fixed.csv']:
        x=rows(f)
        for p in ['2','3','0']:
            sel=[r for r in x if r['p']==p]
            pairs=list(zip(sel[::2],sel[1::2]))
            assert all(a['seed']==b['seed'] and a.get('n')==b.get('n') and float(a['lam'])==0 and float(b['lam'])==.5 for a,b in pairs)
            changes=[(a['seed'],a.get('n'),a['home'] if 'home' in a else Z[int(a['layout'])],Z[int(b['layout'])]) for a,b in pairs if a['layout']!=b['layout']]
            print(f,p,len(pairs),changes,'train, held, held mean diffs',*[round(mean(float(b[k])-float(a[k]) for a,b in pairs),7) for k in ['tail','held_tail','held_mean']], 'mean tail levels',*[round(mean(float(pair[j]['held_tail']) for pair in pairs),6) for j in (0,1)])
    errors=rows('errors.csv')
    for t in dict.fromkeys(r['error'] for r in errors):
        a=[r for r in errors if r['error']==t]
        print(t,sum(int(r['changed']) for r in a),mean(float(r['regret']) for r in a),mean(float(r['relative']) for r in a)*100,max(float(r['relative']) for r in a)*100)
    timing=[]
    for seed in SEEDS:
        for n in (20,30,50,100):
            c=case(n,seed);ans={}
            for method in METHODS:
                f=folder/f'{method}_{seed}_{n}.json'
                if not f.exists() and partial:continue
                r=json.loads(f.read_bytes())
                assert (r['method'],r['seed'],r['n'],r['sha'],r['budget'])==(method,seed,n,run.pf.canonical_hash(c) if hasattr(run,'pf') else run.canonical_hash(c),S)
                assert r.get('end',0)<=S and r['lb']>=0
                if r['ub'] is not None:
                    assert tuple(r['z']) in Z
                    from exact_price import verify
                    v=[verify(c['pts'],c['bases'],r['z'],c['kinds'],w,s) for w,s in zip(c['winds'],r['plans'],strict=True)]
                    assert abs(metric(v,c['winds'],.5)['value']-r['ub'])<=1e-7
                    r['gap']=(r['ub']-r['lb'])/r['ub']
                ans[method]=r
                timing.append({k:r.get(k) for k in ('seed','n','method','status','budget','end','wall','lb','ub','gap','initial','sha')})
            if len(ans)==6:
                assert max(r['lb'] for r in ans.values())<=min(r['ub'] for r in ans.values() if r['ub'] is not None)+1e-7
                assert abs(ans['mipstart']['initial']-ans['warm']['initial'])<1e-8
    if len(timing)==120:save(folder,'timing.csv',timing)
    for n in (20,30,50,100):
        for m in METHODS:
            a=[r for r in timing if r['n']==n and r['method']==m];b=[r for r in a if r['ub'] is not None]
            if not a:continue
            print(n,m,len(a),len(b),round(mean(r['gap'] for r in b)*100,3) if b else '-',round(mean(r['ub'] for r in b),5) if b else '-',round(mean(r['initial'] for r in b),5) if b and b[0]['initial'] else '-', {k:sum(r['status']==k for r in a) for k in set(r['status'] for r in a)})
if __name__=='__main__':summarize(Path(sys.argv[1]) if len(sys.argv)>1 else OUT,'--partial' in sys.argv)
