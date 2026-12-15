"""Rebuild in an isolated output directory. Explicitly no LLM API calls."""
from pathlib import Path
import argparse, shutil, subprocess, sys

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--full',action='store_true',help='also repeat all timing and ablation tests')
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    dest=args.folder.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    def run(*args):
        print('Run',*args,flush=True)
        subprocess.run([sys.executable,'-B',str(root/args[0]),*args[1:]],check=True)
    for task in ('test_geo','test_engine','test_research','test_pricing','test_compact'):
        run(task+'.py')
    shutil.copy2(root/'results'/'diagnoses.json',dest/'diagnoses.json')
    run('history.py','--out',dest)
    run('campaign.py','all','--out',dest)
    run('exact_ten.py','--out',dest)
    run('sensitivity.py','--out',dest)
    run('scale_check.py','--out',dest)
    if args.full:
        run('benchmark.py','--out',dest/'benchmark.json')
        run('ablation.py','--out',dest)
        run('paired_scale.py','--out',dest)
    else:
        shutil.copy2(root/'results'/'benchmark.json',dest/'benchmark.json')
    from verify_lab import verify_archive, summary
    summary(verify_archive(dest))
    if args.full:
        from report import report
        report(dest)

if __name__=='__main__':main()
