from pathlib import Path
import time,subprocess,sys
base=Path(__file__).parent
last=0
while True:
    n=len(list((base/'factorial').glob('*-*.json.gz')))
    if n!=last:
        for f in ['factorial_report.py','check_paths.py']:
            subprocess.run([sys.executable,'-B',str(base/f)],check=True)
        print(time.strftime('%H:%M:%S'),n,flush=True)
        last=n
    if n==160:break
    time.sleep(60)
