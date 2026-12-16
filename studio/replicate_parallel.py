"""Fresh offline run. Uses the same public master and re-pricing kernels as the app."""
import argparse
from pathlib import Path
import parallel_fleet as pf,polish_master,time_price,bundle_price,final_price,parallel_risk,parallel_report

def execute(folder,workers):
    folder.mkdir(parents=True,exist_ok=False)
    sizes=pf.run.SIZES[1:]
    pf.batch(folder,pf.run.SEEDS,pf.run.SIZES,workers,1)
    polish_master.execute(folder,workers,sizes,1)
    time_price.execute(folder,workers,sizes)
    bundle_price.execute(folder,workers,sizes)
    final_price.finish(folder,workers,sizes)
    parallel_risk.execute(folder,workers)
    parallel_report.make(folder,deep=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--workers',type=int,default=5)
    a=p.parse_args();execute(a.out,a.workers)
