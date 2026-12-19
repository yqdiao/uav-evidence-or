"""Recompute improving pricing certificates without repeating all unsuccessful search."""
from factorial import ROOT,checkpoint,pf
from frontier_close import reprice
import json,hashlib,gzip,time,sys
def verify(path):
    x=json.loads(gzip.decompress(path.read_bytes()))
    c,b,name,digest=checkpoint(x['seed'],x['n'])
    assert digest==x['checksum']
    count=0
    for t,updates in zip(x['trace'][1:],x['updates'],strict=True):
        for j,r in zip(t['jobs'],updates,strict=True):
            if not r.get('witness'):continue
            w=r['witness']
            a=reprice((c,j['z'],dict(o=j['o'],plan=[],ub=0.),w,r['budget']))
            assert max(abs(s-t) for s,t in zip(w['low'],a['witness']['low'],strict=True))<1e-7
            assert abs(a['lb']-r['lb'])<1e-7
            count+=1
    return count
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable checks')
    while True:
        files=sorted(ROOT.glob('*-*.json.gz'))
        for path in files:
            marker=ROOT.parent/'runs'/('priced-'+path.name)
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            if marker.exists() and marker.read_text().startswith(sha):continue
            n=verify(path)
            marker.write_text(sha+' '+str(n))
            print(path.name,n,flush=True)
        if len(files)==160 or '--watch' not in sys.argv:break
        time.sleep(40)
