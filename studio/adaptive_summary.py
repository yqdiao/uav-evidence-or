"""Paired summaries. Never select the best repeat or combine bounds across policies."""
from pathlib import Path
import statistics as st,csv
ROOT=Path(__file__).parent/'adaptive'
def summary():
    rows=[]
    for f in ['results.csv','repair.csv']:
        with (ROOT/f).open() as src:rows.extend(csv.DictReader(src))
    assert len(rows)==120
    result=[]
    for mode in ['base4','control4','price4','joint4','repair5']:
        r=[v for v in rows if v['mode']==mode]
        last=[v for v in r if v['budget']=='300']
        def avg(k,y=last):return st.mean(float(v[k]) for v in y)
        assert len(last)==8 and all(float(v['last'])<=float(v['budget']) and float(v['search'])<=300 for v in r)
        group=dict(mode=mode)
        for t in ['15','60','300']:
            group['gap'+t]=avg('gap',[v for v in r if v['budget']==t])
        for k in ['lb','ub','pairs','lb_jobs','ub_jobs','search','wall']:group[k]=avg(k)
        group['hits']=sum(float(v['gap'])<.10 for v in last)
        for s in sorted(set(v['seed'] for v in last)):
            group[s]=avg('gap',[v for v in last if v['seed']==s])
        result.append(group)
        print(mode,*[round(x,6) for x in list(group.values())[1:]])
    print('max search, wall',max(float(v['search']) for v in rows),max(float(v['wall']) for v in rows))
    with (ROOT/'summary.csv').open('w') as f:
        w=csv.DictWriter(f,list(result[0]),lineterminator='\n');w.writeheader();w.writerows(result)
if __name__=='__main__':summary()
