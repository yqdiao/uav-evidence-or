from confirm_search import *
from adaptive_report import check
import csv,statistics as st

def audit(path):
    x=read(path);rows=check(x)
    assert x['seed'] in SEEDS and path.name==f"{x['mode']}_{x['seed']}_{x['repeat']}.json.gz"
    assert x['lanes']==1 and x['seconds']==300 and x['mode'] in MODES
    assert abs(sum(s['jobs'][0]['cpu'] for s in x['trace'][1:])-x['worker_cpu'])<1.e-6
    for r in rows:
        r.update(worker=x['worker_cpu'],parent=x['coordinator_cpu'],skipped=x['duplicates_skipped'],retired=x['retired'])
    return rows

def write(name,rows):
    with (ROOT/name).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)

def report():
    files=[ROOT/f'{mode}_{seed}_{r}.json.gz' for seed in SEEDS for r in (1,2) for mode in MODES]
    with ProcessPoolExecutor(6) as pool:rows=sum(pool.map(audit,files),[])
    assert len(rows)==48 and len(set((v['mode'],v['seed'],v['repeat'],v['budget']) for v in rows))==48
    write('results.csv',rows)
    cap=int(min(v['worker'] for v in rows))
    matched=[]
    for f in files:
        x=read(f);s=max((a for a in x['trace'] if a['cpu']<=cap),key=lambda a:a['t'])
        matched.append(dict(seed=x['seed'],mode=x['mode'],repeat=x['repeat'],cap=cap,spent=s['cpu'],t=s['t'],lb=s['lb'],ub=s['ub'],gap=s['gap']))
    write('cpu.csv',matched)
    for mode in MODES:
        r=[x for x in rows if x['mode']==mode];last=[x for x in r if x['budget']==300]
        print(mode, [round(st.mean(x['gap'] for x in r if x['budget']==t)*100,4) for t in (15,60,300)])
        print('means',[(k,round(st.mean(x[k] for x in last),5)) for k in ['lb','ub','worker','parent','pairs','lb_jobs','retired','skipped']])
        print('by layout',[round(st.mean(x['gap'] for x in last if x['seed']==seed)*100,4) for seed in SEEDS])
        print('cpu',cap,st.mean(x['gap'] for x in matched if x['mode']==mode)*100,'hits',sum(x['gap']<.10 for x in last))
    print('max time',max(x['search'] for x in rows),max(x['wall'] for x in rows))
if __name__=='__main__':report()
