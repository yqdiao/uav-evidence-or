"""One single-worker lane per layout seed. Four work items per round."""
import os
for k in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from cooperative import *
import gzip,sys,traceback
from concurrent.futures import Future, ProcessPoolExecutor
from datetime import datetime,timezone
ROOT=Path(__file__).parent/'factorial'
MODES2=['plain2','dynamic2','tail2','joint2']
SEEDS2=[4253,6827,911,42,7919,1729,73,2026,3109,5521]
class Lane:
    def submit(self,fn,arg):
        x=Future()
        x.set_result(fn(arg))
        return x
def lane(k):
    import large_lbbd
    seed=SEEDS2[k]
    warm()
    for idx in range(4):
        n=(30,20,50,100)[(idx+k//2)%4]
        c,b,name,checksum=checkpoint(seed,n)
        for a in range(4):
            mode=MODES2[(a+k+idx)%4]
            tag=f'{seed}-{n}-{mode}'
            path=ROOT/(tag+'.json.gz')
            if path.exists():continue
            print(datetime.now(timezone.utc),tag,flush=True)
            try:
                start=time.monotonic()
                marks=[15,60,300];points=[]
                def emit(v):
                    if v['type']!='step':return
                    if marks and v['t']>=marks[0]:
                        while marks and v['t']>=marks[0]:marks.pop(0)
                        save(ROOT/(tag+'.progress'),points)
                    points.append([v['t'],v['lb'],v['ub'],v['gap']])
                r=large_lbbd.solve_cooperative(c,b,Lane(),300,mode,.5,emit)
                r.update(checkpoint=name,checksum=checksum,wall=time.monotonic()-start,lane=k)
                save(path,r)
                (ROOT/(tag+'.progress')).unlink(missing_ok=True)
            except Exception:traceback.print_exc()
def save(path,r):
    tmp=path.with_suffix('.tmp'+path.suffix)
    tmp.write_bytes(gzip.compress(json.dumps(r,separators=(',',':'),allow_nan=False).encode(),compresslevel=1,mtime=0))
    tmp.replace(path)
if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=10) as pool:list(pool.map(lane,range(10)))
