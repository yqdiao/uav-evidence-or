from cooperative import *
import large_lbbd
def main():
    assert tail([2,3,1],[.2,.05,.75],.9)[1]>.49
    with pf.pool(4) as pool:
        list(pool.map(warm_job,range(4)))
        for seed,n in [(4253,30),(6827,30),(911,20),(42,50),(7919,100)]:
            c,b,_,_=checkpoint(seed,n)
            for mode in MODES:
                r=large_lbbd.solve_cooperative(c,b,pool,4,mode)
                a=r['trace'];v=a[-1]
                assert all(j['lb']<=j['ub']+1e-7 for j in a)
                print(seed,n,mode,len(a)-1,round(a[0]['gap']*100,3),round(v['gap']*100,3),round(r['elapsed'],3),flush=True)
                folder=Path(__file__).parent/'runs/coop';folder.mkdir(exist_ok=True,parents=True)
                (folder/f'{seed}-{n}-{mode}.json').write_text(json.dumps(r,allow_nan=False))
if __name__=='__main__':main()
