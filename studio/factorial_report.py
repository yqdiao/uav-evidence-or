"""Anytime checkpoints, area under gap, target hits, paired contrasts and integrity checks."""
import math,statistics as st, csv,json,gzip,hashlib
from factorial import ROOT,MODES2,SEEDS2,SIZES
from cooperative import checkpoint,tail,pf,Master,score
def audit(path):
    x=json.loads(gzip.decompress(path.read_bytes()))
    c,b,_,digest=checkpoint(x['seed'],x['n'])
    assert digest==x['checksum'] and pf.canonical_hash(c)==x['sha']
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],c['capacity'],p,.9,.5)
    for batch in b:m.apply(batch[0]['i'],batch)
    def same(t):
        s=m.optimize()
        assert all(abs(s[k]-t[k])<=1.e-7 for k in ('ub','lb'))
        assert abs(t['gap']-(1-s['lb']/s['ub']))<1.e-7
    tr=x['trace'];same(tr[0])
    assert len(tr)==len(x['updates'])+1
    visits={};hits=0
    for a,t,data in zip(tr[:-1],tr[1:],x['updates'],strict=True):
        assert t['t']>=a['t'] and t['lb']>=a['lb']-1e-8 and t['ub']<=a['ub']+1.e-8
        for j,r in zip(t['jobs'],data,strict=True):
            i,o=j['i'],j['o'];assert tuple(j['z'])==m.homes[i]
            if j['role']=='LB':
                if r['witness']:
                    u=r['witness']['dual']
                    assert min(u[c['n']:])>=0 and abs(sum(u[c['n']:])-.07)<1.e-8
                    assert abs(sum(u[:c['n']])+sum(r['witness']['low'])-1.e-7-r['lb'])<1.e-7
                    m.theta[i,o]=max(m.theta[i,o],r['lb']-1.e-9)
                else:assert r['lb']<=m.theta[i,o]+1e-7
            elif r['ub']<m.upper[i][o]:
                v=pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],r['plan'])
                assert abs(v-r['ub'])<1e-7
                m.upper[i][o]=r['ub']
            assert m.theta[i,o]<=m.upper[i][o]+1e-7
    same(tr[-1]);same(x['policy'])
    assert abs(m.optimize()['lb']-x['master']['value'])<1e-6
    out=[]
    for budget in [15,60,300]:
        history=[a for a in tr if a['t']<=budget];end=history[-1]
        area=sum(a['gap']*(b['t']-a['t']) for a,b in zip(history,history[1:]+[dict(t=budget)]))/budget
        target=.05 if c['n']<=30 else .1
        hit=next((v['t'] for v in history if v['gap']<target),None)
        out.append(dict(seed=c['seed'],n=c['n'],mode=x['mode'],budget=budget,sha=x['sha'],rounds=len(history)-1,
            initial_gap=tr[0]['gap'],lb=end['lb'],ub=end['ub'],gap=end['gap'],mean_gap=area,first_hit=hit,
            hit=int(hit!=None),target=target,elapsed=end['t'],lower_gain=end['lb']-tr[0]['lb'],upper_gain=tr[0]['ub']-end['ub']))
    return out
def write(name,rows):
    with (ROOT/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def report():
    rows=[]
    for f in sorted(ROOT.glob('*-*.json.gz')):
        cache=ROOT.parent/'runs'/('audit-'+f.name+'.json')
        sha=hashlib.sha256(f.read_bytes()).hexdigest()
        if not cache.exists() or json.loads(cache.read_bytes())[0]!=sha:
            cache.write_text(json.dumps([sha,audit(f)]))
        rows+=json.loads(cache.read_bytes())[1]
    if not rows:return
    write('results.csv',rows)
    print('checked',len(rows)//3,flush=True)
    if len(rows)!=480:return
    idx={(a['n'],a['seed'],a['mode'],a['budget']):a for a in rows}
    assert len(idx)==480
    summary=[];contrasts=[]
    for budget in [15,60,300]:
        for n in [0,*SIZES]:
            sub=[v for v in rows if (n==0 or v['n']==n) and v['budget']==budget]
            for mode in MODES2:
                a=[v for v in sub if v['mode']==mode]
                summary.append(dict(n=n,budget=budget,mode=mode,count=len(a),hits=sum(v['hit'] for v in a),
                 **{k:st.mean(v[k] for v in a) for k in ['initial_gap','lb','ub','gap','mean_gap','lower_gain','upper_gain','rounds']}))
            for base,new in [('plain2','dynamic2'),('plain2','tail2'),('dynamic2','joint2'),('tail2','joint2'),('plain2','joint2')]:
                pairs=[(a,idx[a['n'],a['seed'],new,budget]) for a in sub if a['mode']==base]
                assert all(a['sha']==b['sha'] and abs(a['initial_gap']-b['initial_gap'])<1e-9 for a,b in pairs)
                d=[100*(a['gap']-b['gap']) for a,b in pairs]
                contrasts.append(dict(n=n,budget=budget,base=base,new=new,mean_gain_pp=st.mean(d),median_gain_pp=st.median(d),
                    wins=sum(t>1e-6 for t in d),losses=sum(t< -1e-6 for t in d),ties=sum(abs(t)<=1e-6 for t in d)))
    write('summary.csv',summary);write('contrasts.csv',contrasts)
    print([tuple([v['budget'],v['mode'],round(100*v['gap'],3),v['hits']]) for v in summary if not v['n']])
if __name__=='__main__':report()
