"""Offline rerun from frozen historical inputs, without any API calls."""
from pathlib import Path
import shutil,subprocess,sys
from frontier_cds import OUT
if __name__=='__main__':
    if len(sys.argv)!=2 or not __debug__:raise SystemExit('python3 -B studio/replicate_frontier.py NEW_DIRECTORY')
    folder=Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True,exist_ok=False)
    for k in ('era5.zip','era5.nc','cds.json'):shutil.copyfile(OUT/k,folder/k)
    for k in ('ne.zip','sw.zip','se.zip'):shutil.copyfile(OUT/k,folder/k)
    for name in ('event_grid','test_frontier','mixed_study','risk_path','risk_analysis','price_trials','scale_bounds','price_large','tighten_mixed','improve','reprice','frontier_report','verify_frontier'):
        cmd=[sys.executable,'-B',str(Path(__file__).with_name(name+'.py'))]
        if name!='test_frontier':cmd+=['--out',str(folder)]
        if name=='verify_frontier':cmd+=['--deep']
        print(name,flush=True)
        subprocess.run(cmd,check=True)
