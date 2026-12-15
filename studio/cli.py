import argparse,json
from engine import run
p=argparse.ArgumentParser()
p.add_argument('event',nargs='?',default='2023-01')
p.add_argument('--mode',choices=['R','S','M'],default='R')
p.add_argument('--paid',action='store_true')
p.add_argument('--field',choices=['event','records','stats','winds','result','places','usage'])
a=p.parse_args()
if a.mode!='R' and not a.paid:p.error('请确认付费调用后使用 --paid')
r=run(a.event,a.mode)
print(json.dumps(r[a.field] if a.field else r,ensure_ascii=False,indent=2))
