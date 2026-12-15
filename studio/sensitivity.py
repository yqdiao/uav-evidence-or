"""Exact discrete-distribution sensitivity. No holdout is used to fit or select."""
from pathlib import Path
import argparse, json, tempfile, subprocess
import engine, exact_ten, campaign as run
from compile_tasks import local

def sensitivity(folder,exe):
    source=folder/'training.json'
    data=json.loads(source.read_bytes())
    dp=json.loads((folder/'exact_ten.json').read_bytes())
    stats,winds=engine.scenarios(dict(engine.events[run.HELD[0]],T0=run.T0),150,42)
    assert stats['train_ids']==data['stats']['train_ids']
    assert len(winds)==150
    release=dict(train_sha256=engine.digest(source.read_bytes()),winds=winds,cases=[])
    for c in data['cases']:
        if c['n']!=10:continue
        pts=[local(g) for g in c['nodes']]
        ref=next(r for r in dp['cases'] if r['seed']==c['seed'])
        records=exact_ten.solve(exe,pts,winds)
        policies=[]
        for lam in run.LAMBDAS:
            old=run.choose(ref['patterns'],data['winds'],lam)
            new=run.choose(records,winds,lam)
            common=run.risk(records[old['index']]['loss'],winds,lam)
            assert common['value']>=new['value']-1.e-8
            policies.append(dict(lam=lam,old_z=old['z'],new_z=new['z'],value30=old['value'],value150=new['value'],
                frozen_on150=common['value'],regret=common['value']-new['value']))
        release['cases'].append(dict(seed=c['seed'],patterns=records,policies=policies))
        print(c['seed'],[(p['lam'],p['old_z'],p['new_z'],p['regret']) for p in policies],flush=True)
    run.write(folder/'sensitivity.json',release)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=run.OUT)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        exe=Path(temp)/'subset'
        subprocess.run(['c++','-std=c++17','-O3',str(Path(__file__).with_name('duty_dp.cpp')),'-o',str(exe)],check=True)
        sensitivity(a.out,exe)
