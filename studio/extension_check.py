"""Audit route physics, all joint probability inputs and model-to-model comparisons."""
import json,math,itertools,hashlib,csv
from collections import defaultdict
from pathlib import Path
import engine,external_eval as ext,fleet,rolling,campaign as run,verify_lab,pricing,new_wind as nw
from check_solution import check
from paper_solver import instance,canonical_hash

def pairs(rows):
    assert len(rows)==len(run.SEEDS)*len(run.SIZES)
    assert [(r['seed'],r['n']) for r in rows]==list(itertools.product(run.SEEDS,run.SIZES))
def validate(folder=ext.OUT,partial=False,deep=False,include_matched=True):
    if not __debug__:raise RuntimeError('disable -O')
    read=lambda name:json.loads((folder/(name+'.json')).read_bytes())
    train=run.OUT/'training.json'
    old=json.loads(train.read_bytes())
    sha=nw.sha(train)
    w=old['winds']
    strong=read('tight');outside=read('external')
    assert strong['train_sha256']==outside['train_sha256']==sha
    assert strong['rounds']==120 and strong['workers']==2
    for name,data in ext.winds().items():assert data==outside[name]
    if deep:
        import gzip
        raw_path=nw.BASE/'ibtracs.WP.20261215.csv.gz'
        with gzip.open(raw_path,'rt',encoding='utf-8-sig') as stream:
            rows=[row for row in csv.DictReader(stream) if row['SEASON']=='2026' and row['BASIN']=='WP']
        with (nw.BASE/'tracks.csv').open() as stream:
            table=csv.DictReader(stream)
            assert list(table)==[{k:r[k] for k in table.fieldnames} for r in sorted(rows,key=lambda r:r['SID'])]
        assert max(r['ISO_TIME'] for r in rows)==json.loads((nw.BASE/'freeze.json').read_bytes())['last']
        with gzip.open(nw.BASE/'ibtracs.WP.20261215.csv.gz','rb') as raw:
            assert hashlib.file_digest(raw,'sha256').hexdigest()==json.loads((nw.BASE/'freeze.json').read_bytes())['source_sha256']
    points=defaultdict(list)
    with (nw.BASE/'tracks.csv').open() as f:
        for r in csv.DictReader(f):points[r['SID']].append(r)
    eligible=[]
    for sid,rr in sorted(points.items()):
        best=min(rr,key=lambda r:(nw.distance(r),r['ISO_TIME']))
        if 6<=nw.stamp(best['ISO_TIME']).month<=11 and nw.distance(best)<=800:eligible.append(best)
    assert eligible==[e['closest'] for e in nw.events()]
    assert len(eligible)==5 and len(outside['winds'])==125
    cds=read('cds_check')
    assert len({r['sid'] for r in cds})==len(cds)>=1
    for r in cds:
        assert r['sid'] in {e['SID'] for e in eligible} and r['file']==r['sid']+'.nc'
        assert r['sha256']==nw.sha(nw.BASE/r['file'])
        if deep:assert nw.extract(nw.BASE/r['file'],nw.datetime.fromisoformat(r['hours'][0]['utc']))['hours']==r['hours']
        wind=[x for x in outside['winds'] if x['sid']==r['sid']]
        assert len(wind)==len(r['hours'])==25
        errors=[]
        for q,v in zip(wind,r['hours']):
            assert q['utc']==v['utc'][:16]+'Z'
            errors.append(math.hypot(q['u']-v['u'],q['v']-v['v']))
        assert abs(r['max_error']-max(errors))<1.e-9
        assert abs(r['mean_error']-sum(errors)/25)<1e-9
        assert r['threshold_flips']==sum(math.hypot(v['u'],v['v'])>10 for v in r['hours'])
    ff=read('fleet');fh=read('fleet_hold');dp=read('fleet_exact')
    bases,nodes=fleet.candidates()
    assert ff['bases']==fh['bases']==bases and ff['source_nodes']==fh['source_nodes']==nodes
    assert ff['source_hash']==sha and fh['source_hash']==dp['source_hash']==nw.sha(folder/'fleet.json')
    assert ff['wind_hash']==canonical_hash(w) and fh['wind_hash']==canonical_hash(outside['winds'])
    for o in (strong,outside,ff,fh):pairs(o['cases'])
    assert [c['seed'] for c in dp['cases']]==list(run.SEEDS)
    counts=defaultdict(int)
    for a,rec,e,b,h in zip(old['cases'],strong['cases'],outside['cases'],ff['cases'],fh['cases']):
        pts=[run.local(g) for g in a['nodes']]
        assert rec['instance']==canonical_hash(instance(pts,w,.9,.5,90,2))
        assert len(rec['bounds'])==3 and rec['seconds']>0
        new=[]
        for z,lb in zip(a['patterns'],rec['bounds']):
            assert len(lb)==len(w)
            assert all(x-1.e-7<=y<=q+1e-7 for x,y,q in zip(z['lb'],lb,z['loss']))
            new.append(dict(z,lb=lb))
            if deep:
                import strong as strength
                for j,v in enumerate(w):
                    t=pricing.physics(pts,z['z'],v)
                    val=max(z['lb'][j],strength.certified(t,2,75),strength.walk(t,2,z['seed_loss'][j],120))
                    assert abs(val-lb[j])<1.e-6
            counts['scenario_bounds']+=len(w)
        assert rec['policies']==[run.choose(new,w,k) for k in run.LAMBDAS]
        assert abs(rec['policies'][1]['lb']-rec['lb'])<=1e-6 and abs(rec['ub']-rec['policies'][1]['ub'])<=1e-8
        assert e['policies']==[p['z'] for p in a['policies']]
        assert sorted({tuple(p['z']) for p in a['policies']})==[tuple(r['z']) for r in e['plans']]
        for entry in e['plans']:
            verify_lab.verify_plan(pts,entry['z'],entry['routes'],outside['winds'],entry['loss'],.5)
            assert entry['scores']==ext.score(entry['loss'],outside['winds'])
            counts['fixed_test']+=len(entry['loss'])
        zs={z for j,m in fleet.DESIGNS for z in itertools.combinations(range(j),m)}
        assert len(b['patterns'])==len(zs)==141 and {tuple(p['z']) for p in b['patterns']}==zs
        assert len(b['designs'])==len(fleet.DESIGNS)
        for (j,m),d in zip(fleet.DESIGNS,b['designs']):
            pat=[r for r in b['patterns'] if len(r['z'])==m and max(r['z'])<j]
            assert (d['j'],d['m'],d['count'])==(j,m,math.comb(j,m))
            pat.sort(key=lambda r:r['z'])
            assert d['policies']==[run.choose(pat,w,k) for k in run.LAMBDAS]
        held=sorted({tuple(p['z']) for d in b['designs'] for p in d['policies']})
        assert held==[tuple(r['z']) for r in h['plans']]
        for r in b['patterns']:
            assert len(r['loss'])==len(r['lb'])==len(w)
            assert all(0<=x<=y+1e-7 for x,y in zip(r['lb'],r['loss']))
            if deep:
                rebuilt=fleet.evaluate(pts,bases,r['z'],w,True)
                assert rebuilt['loss']==r['loss'] and rebuilt['lb']==r['lb']
            if tuple(r['z']) in held:
                fleet.replay(pts,bases,r['z'],w,r)
                counts['fleet_train_replay']+=len(w)
            counts['fleet_train']+=len(w)
        for r in h['plans']:
            fleet.replay(pts,bases,r['z'],outside['winds'],r)
            assert r['scores']==ext.score(r['loss'],outside['winds'])
            counts['fleet_test']+=len(r['loss'])
        if a['n']==10:
            oracle=next(q for q in dp['cases'] if q['seed']==a['seed'])
            assert len(oracle['values'])==141 and len(oracle['decisions'])==5
            exact=[]
            for r,v in zip(b['patterns'],oracle['values']):
                assert len(v)==len(w)
                assert all(x-1.e-7<=y<=q+1.e-7 for x,y,q in zip(r['lb'],v,r['loss']))
                if max(r['z'])<3 and len(r['z'])==2:
                    ref=next(x for x in new if x['z']==r['z'])
                    assert all(x-1e-7<=y<=q+1e-7 for x,y,q in zip(ref['lb'],v,ref['loss']))
                exact.append(dict(z=r['z'],loss=v,lb=v,status='VERIFIED'))
                counts['fleet_oracle']+=len(v)
            for d,o in zip(b['designs'],oracle['decisions']):
                assert d['j']==o['j'] and d['m']==o['m'] and len(o['decisions'])==2
                sub=sorted([p for p in exact if len(p['z'])==d['m'] and max(p['z'])<d['j']],key=lambda x:x['z'])
                for p,q in zip(d['policies'],o['decisions']):
                    opt=run.choose(sub,w,p['lam'])
                    assert opt==q['opt'] and p['z']==q['z']
                    assert abs(q['ratio']-(p['ub']/opt['ub']-1))<1e-8
                    locked=next(x for x in sub if x['z']==p['z'])
                    assert abs(q['deployment']-(run.risk(locked['loss'],w,p['lam'])['value']/opt['ub']-1))<1e-8
        if a['n']>=30:
            for phase in (('cold','warm','matched') if include_matched and (folder/'matched').exists() else ('cold','warm')):
                f=folder/phase/("n%d_s%d.json"%(a['n'],a['seed']))
                if partial and not f.exists():continue
                d=json.loads(f.read_bytes())
                assert d['n']==a['n'] and d['seed']==a['seed'] and d['sha256']==sha and d['instance']==rec['instance']
                assert d['status'] in ('LIMIT','OPTIMAL_TOL') and d['limit']==60 and d['wall_s']>=d['build_s']>0
                assert d['lb'] is None or d['lb']<=rec['ub']+1e-6
                assert d['ub'] is None or d['ub']>=rec['lb']-1.e-6
                if phase=='matched':
                    paired=json.loads((folder/'warm'/f.name).read_bytes())
                    assert d['version']==paired['version'] and d['archived_ub'] is None and d['max_violation'] is None
                if phase=='warm':assert abs(d['archived_ub']-rec['ub'])<1e-6 and d['max_violation']<1e-7
                if d['ub'] is not None:
                    sol=d['solution'];z=sol['z']
                    check(instance(pts,w,.9,.5,90,2),dict(home=z,selected_bases=z,scenarios=sol['plans'],objective=d['ub']),tol=1.e-7)
                counts[phase]+=1
    tr=read('rolling_train');ho=read('rolling_hold')
    assert ho['source_hash']==nw.sha(folder/'rolling_train.json') and tr['bases']==bases
    assert len(tr['cases'])==len(ho['cases'])==25
    ids=set()
    for year in range(2022,2027):
        fold=rolling.split(year)
        assert tr['folds'][str(year)]=={k:fold[k] for k in ('stats','cutoff','train')}
        assert ho['folds'][str(year)]=={k:fold[k] for k in ('test','excluded')}
        new_ids={r['sid'] for r in fold['test']}
        assert not ids.intersection(new_ids)
        ids|=new_ids
    counts['test_storm_ids']=len(ids)
    for c,h,(year,s) in zip(tr['cases'],ho['cases'],itertools.product(range(2022,2027),run.SEEDS)):
        assert c['year']==h['year']==year and c['seed']==h['seed']==s
        tw=tr['folds'][str(year)]['train'];vw=ho['folds'][str(year)]['test']
        assert len(c['decisions'])==5 and len(c['patterns'])==141
        for d,(j,m) in zip(c['decisions'],fleet.DESIGNS):
            sub=sorted([dict(p,lb=p['loss'],status='VERIFIED') for p in c['patterns'] if len(p['z'])==m and max(p['z'])<j],key=lambda r:r['z'])
            assert (d['j'],d['m'])==(j,m) and len(sub)==math.comb(j,m)
            assert d['policies']==[run.choose(sub,tw,k) for k in run.LAMBDAS]
        assert sorted({tuple(p['z']) for d in c['decisions'] for p in d['policies']})==[tuple(q['z']) for q in h['plans']]
        for q in h['plans']:
            assert len(q['loss'])==len(vw) and q['scores']==ext.score(q['loss'],vw)
            counts['rolling_test']+=len(vw)
    if (folder/'bound_study.json').exists():
        import bound_study
        assert len(bound_study.audit(folder,old,strong,deep))==5
        counts['iteration_pairs']=2250
    return dict(counts)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--deep',action='store_true')
    p.add_argument('--partial',action='store_true')
    p.add_argument('--out',type=Path,default=ext.OUT)
    a=p.parse_args()
    print(validate(a.out,a.partial,a.deep))
