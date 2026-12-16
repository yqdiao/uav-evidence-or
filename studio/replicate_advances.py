"""Regenerate the study from the frozen, checked parallel LBBD checkpoint."""
import argparse,subprocess,sys
from pathlib import Path
import verify_parallel
def execute(out):
    out=out.resolve();out.mkdir(parents=True,exist_ok=False)
    verify_parallel.quick()
    def call(module,*args):
        subprocess.run([sys.executable,'-B',str(Path(__file__).with_name(module+'.py')),'--out',str(out),*args],check=True)
    for step in ['boost','join_price','exchange','transfer','intensify','focus_price','exhaust','active_price','strengthen_tail','frontier_close','last_price','repair_final','ray_price','field_data']:
        call(step)
    call('compare_grid','--methods','full','point','plain','milp')
    call('compare_grid','--methods','warm','mipstart','--seeds','42','--seconds','20')
    from label_ablation import compare
    compare(out)
    call('advance_report')
    call('verify_advances','--deep')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);execute(p.parse_args().out)
