"""Actual wall times include post-deadline work. Only committed values count for comparison."""
from phase_run import ROOT,MODES,read
from phase_report import write
from statistics import mean
def report():
    times=[]
    for f in sorted(ROOT.glob('run_*.json.gz')):
        x=read(f)
        tr=[t for t in x['trace'] if t['t']<=300]
        assert tr and x['wall']>=tr[-1]['t']
        switches={phase:next((t['t'] for t in tr[1:] if t['jobs'][0]['phase']==phase),None) for phase in ['routes','feedback','pricing']}
        times.append(dict(file=f.name,mode=x['mode'],n=x['n'],seed=x['seed'],repeat=x['repeat'],last_commit=tr[-1]['t'],wall=x['wall'],
            overshoot=max(0,x['wall']-300),**switches))
    assert len(times)==96
    write('timing.csv',times)
    for m in MODES:
        q=[a for a in times if a['mode']==m]
        print(m,[round(mean(a[k] for a in q),3) for k in ['last_commit','wall','overshoot']],max(a['wall'] for a in q))
if __name__=='__main__':report()
