"""Rerun certificates and compare each terminal record with the archive."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import subprocess, json, argparse, hashlib, csv

here=Path(__file__).resolve().parent
def index(raw):
    data={}
    for line in raw:
        entry=json.loads(line)
        k=entry['id']
        if k in data:raise ValueError('duplicate proof '+k)
        data[k]=entry
    return data
def task(root,i,hold,skip60):
    flags=['--hold'] if hold else []
    if skip60:flags.append('--only120')
    return subprocess.run(['node',str(here/'proof.cjs'),str(root),str(i),*flags],check=True,
                          stdout=subprocess.PIPE,text=True).stdout.splitlines()
def output(path,runs,hold):
    rows=list(csv.DictReader((path/'endpoints.csv').open()))
    expected={f"{r['mode']}-{r['limit']}-{r['rep']}-{r['index']}":r for r in rows}
    assert len(runs)==len(expected)==(72 if hold else 216) and expected.keys()==runs.keys()
    assert {x.name for x in (path/'evidence').glob('*.json.gz')}=={k+'.json.gz' for k in runs}
    limits={'trees','jointCalls','subsets','cutValid','nodes','prices','splits','resumes','rows'}
    for k,e in runs.items():
        r=expected[k]
        assert e['sha']==hashlib.sha256((path/'evidence'/(k+'.json.gz')).read_bytes()).hexdigest()
        assert abs(e['lb']-float(r['lb']))<1e-8 and abs(e['signedError'])<1e-8
        assert e['events']==int(r['proofEvents']) and all(e[f]==int(r[f]) for f in limits),k
        assert set(e['without'])=={'base','broadcast','local','projection','price','branch'}
        assert all(e['initial']-1e-9<=v<=e['lb']+1e-9 for v in e['without'].values())
    return ''.join(json.dumps(runs[k],separators=(',',':'),sort_keys=True)+'\n' for k in sorted(runs))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hold',action='store_true')
    parser.add_argument('--jobs',type=int,choices=range(1,9),default=2)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--publish',action='store_true',help='Create a missing replay index for a new result set.')
    parser.add_argument('--load-60',type=Path,nargs='+',help='Release build only. Join pre-computed 15/60 logs to fresh 120 runs.')
    args=parser.parse_args()
    path=args.archive or (here/'hold' if args.hold else here)
    out=path/'proof_index.jsonl'
    if args.load_60 and (args.hold or not args.publish):parser.error('only for main release build')
    if args.publish and out.exists():parser.error('index already exists')
    parts=[]
    for p in args.load_60 or []: parts.extend(p.read_text().splitlines())
    if parts:assert len(index(parts))==144
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs={pool.submit(task,path,i,args.hold,bool(parts)):i for i in range(8)}
        for f in as_completed(jobs):
            lines=f.result()
            parts.extend(lines)
            print('Layout',jobs[f],len(lines),'records replayed',flush=True)
    runs=index(parts)
    body=output(path,runs,args.hold)
    if args.publish:out.write_text(body)
    else:
        ref=index(out.read_text().splitlines())
        for key,r in runs.items():
            e=ref[key]
            for field,v in r.items():
                if field=='without':assert all(abs(x-e[field][k])<=1e-8 for k,x in v.items())
                elif field in ('signedError','lb','initial'):assert abs(v-e[field])<=1e-8
                else:assert v==e[field],(key,field)
        assert ref.keys()==runs.keys()
    for name in ['events','cutValid','prices','nodes','splits','resumes']:
        print(name,sum(e[name] for e in runs.values()))
    print('PASS',len(runs),'terminal bounds; maximum absolute deviation',max(abs(r['signedError']) for r in runs.values()))
if __name__=='__main__':main()
