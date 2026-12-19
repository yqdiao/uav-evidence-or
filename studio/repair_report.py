from adaptive_report import *
if __name__=='__main__':
    files=sorted(ROOT.glob('repair_*.json.gz'))
    assert len(files)==8
    with ProcessPoolExecutor(4) as pool:rows=sum(pool.map(process,files),[])
    assert len(rows)==24 and {(r['seed'],r['repeat'],r['budget']) for r in rows}=={(s,h,t) for s in SEEDS for h in [1,2] for t in [15,60,300]}
    with (ROOT/'repair.csv').open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    print(st.mean(r['gap'] for r in rows if r['budget']==300))
