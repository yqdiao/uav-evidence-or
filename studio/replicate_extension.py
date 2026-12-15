"""Offline experiment entry point. All writes go to a fresh directory."""
from pathlib import Path
import argparse,shutil,subprocess,sys,os
ROOT=Path(__file__).resolve().parent
ARCHIVE=ROOT/'extension'
def run(script,*args):
    cmd=[sys.executable,'-B',str(ROOT/(script+'.py')),*map(str,args)]
    print('>>>',script,*args,flush=True)
    subprocess.run(cmd,check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1'))
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('out',type=Path,nargs='?',help='empty new location for computed results')
    a.add_argument('--reuse-timings',action='store_true',help='copy 45 recorded MILP solves instead of timing them')
    a.add_argument('--audit-only',action='store_true',help='validate archived results including scenario bounds')
    v=a.parse_args()
    if not __debug__ or os.getenv('PYTHONOPTIMIZE'):a.error('assertions required')
    if v.audit_only:
        if v.out or v.reuse_timings:a.error('--audit-only takes no destination or timing mode')
        run('verify_lab')
        run('extension_check','--deep')
        run('verify_blocks')
        return
    if not v.out:a.error('specify new output directory')
    out=v.out.resolve()
    if out.exists() or out.is_relative_to(ARCHIVE):a.error('choose a new directory outside the archive')
    out.mkdir(parents=True)
    run('test_strong')
    run('shared_milp','--test')
    for script in ('tighten','bound_study','fleet','external_eval','fleet_exact','rolling'):
        run(script,'--out',out)
    run('external_eval','--cds','--out',out)
    for mode,solver in [('cold','shared_milp'),('warm','warm'),('matched','warm')]:
        if v.reuse_timings:
            shutil.copytree(ARCHIVE/mode,out/mode)
            continue
        import campaign
        for seed in campaign.SEEDS:
            for n in campaign.SIZES:
                if n>=30:run(solver,'--n',n,'--seed',seed,'--limit',60,'--out',out/mode,*(['--cold'] if mode=='matched' else []))
    run('extension_report','--out',out)
    run('verify_blocks','--out',out)
    shutil.copyfile(ROOT/'EXTENSION.md',out/'METHOD.md')
    report=out/'REPORT.md'
    report.write_text(report.read_text().replace('../EXTENSION.md','METHOD.md')+
        ('\n本次复现沿用已归档的冷、热启动计时，其余实验重新计算。\n' if v.reuse_timings else ''))
    print('Completed',report)
if __name__=='__main__':main()
