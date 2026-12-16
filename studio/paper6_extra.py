"""Separate, post-hoc search. Never pool these results into the main full runs."""
import argparse
import csv
import io
import time
from hashlib import sha256
from pathlib import Path

from mixed_master import Master
from paper6_long import SEEDS, SIZES, OUT, pf, frozen, read, store
from paper6_long_report import gap, close, ru
from join_price import join
from frontier_close import reprice


def state(x):
    c = x['instance']
    m = Master(c['kinds'], c['capacity'], [w['p'] for w in c['winds']])
    witnesses = {}
    plans = {}
    for b in x['batches']:
        i = b[0]['i']
        m.apply(i,b)
        for o,r in enumerate(b):
            plans[i,o] = r['plan']
    for h in x['extra'] + [h for p in x['passes'] for h in p['extra']]:
        i = h['i']
        for o,r in enumerate(h['rows']):
            if r['ub'] < m.upper[i][o]:
                plans[i,o] = r['plan']
            w = r.get('witness')
            if w and 'low' in w:
                value = sum(w['dual'][:-3])+sum(w['low'])
                if (i,o) not in witnesses or value > witnesses[i,o][0]:
                    witnesses[i,o] = (value,w)
        m.refine(i,h['rows'])
    for k in ('lb','ub'):
        close(m.optimize()[k],x['result'][k])
    return m, plans, witnesses


def step(job):
    c,z,o,p,lb,ub,w = job
    n = c['n']
    r = dict(o=o,lb=lb,ub=ub,plan=p,trials=[])
    if not w or ub-lb <= 1.e-6:
        return r
    args = c['pts'], c['bases'], z, c['kinds'], c['winds'][o]
    if n == 100:
        a = reprice((c,z,r,w,600000))
        if a['lb'] > lb:
            r.update(lb=a['lb'],witness=a['witness'])
        return r
    # Larger thresholds than the original run, capped pools and 18M pairs.
    factors = {20:(.12,.09,.07),30:(.085,.067,.054),50:(.038,.025,.015)}[n]
    base = sum(w['dual'][:n])+sum(w['low'])-1e-7
    for ratio in factors:
        target = min(ub,base*(1+ratio))
        if target <= lb+1e-6:
            break
        t = join(args,w['dual'],w['low'],target,600000 if n<50 else 300000,True)
        r['trials'].append(t)
        if t['done']:
            r['lb'] = max(lb,t['lb'])
            if t.get('ub',ub) < ub:
                r.update(ub=t['ub'],plan=t['plan'])
            break
    return r


def one(folder,n,seed,pool,check,workers,summary):
    src = folder/f'long_{seed}_{n}.json.gz'
    dest = folder/f'extra_{seed}_{n}.json.gz'
    x = read(src)
    c = frozen(seed,n)
    assert pf.canonical_hash(c) == x['sha'] == pf.canonical_hash(x['instance'])
    m, plans, witnesses = state(x)
    cut = .05 if n<=30 else .10
    before = m.optimize()
    if gap(before) < cut:
        assert not dest.exists()
        return None
    sha = sha256(src.read_bytes()).hexdigest()
    if check or summary:
        log = read(dest)
        assert log['parent_sha256'] == sha
    else:
        log = dict(parent_sha256=sha,workers=workers,blocks=[])
    visited = set()
    for j in range(6):
        s = m.optimize()
        i = s['master']
        if gap(s) < cut or i in visited:
            break
        visited.add(i)
        jobs = [(c,m.homes[i],o,plans[i,o],float(m.theta[i,o]),m.upper[i][o],
                 witnesses.get((i,o),(None,None))[1]) for o in range(30)]
        tic = time.monotonic()
        rows = log['blocks'][j]['rows'] if summary else list(pool.map(step,jobs))
        elapsed = time.monotonic()-tic
        if check or summary:
            entry = log['blocks'][j]
            assert entry['i'] == i and rows == entry['rows']
        for o,r in enumerate(rows):
            args = c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o]
            close(r['ub'],pf.bp.verify(*args,r['plan']))
            cert = float(m.theta[i,o])
            if r.get('witness'):
                u = r['witness']
                cert = max(cert,sum(u['dual'][:n])+sum(u['low'])-1.e-7)
            for t in r['trials']:
                if t['done']:
                    assert max(t['vis'])<=t['limit']
                    cert = max(cert,t['lb'])
                else:
                    assert 'lb' not in t
            close(r['lb'],cert)
            plans[i,o] = r['plan']
        m.refine(i,rows)
        s = m.optimize()
        if not (check or summary):
            log['blocks'].append(dict(i=i,rows=rows,seconds=elapsed,result=s))
        else:
            for k in ('lb','ub'):
                close(s[k],entry['result'][k])
        print(n,seed,j,i,round(100*gap(s),5),flush=True)
    assert len(log['blocks']) == len(visited)
    s = m.optimize()
    close(s['lb'],m.milp()['value'])
    assert s['lb'] >= before['lb']-1e-8 and s['ub'] <= before['ub']+1e-8
    i = s['best']
    v = [pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],w,plans[i,o])
         for o,w in enumerate(c['winds'])]
    mu,t = ru(v,c['winds'],.9)
    close(mu+.5*t,s['ub'])
    if not (check or summary):
        store(dest,log)
    return dict(n=n,seed=seed,sha=x['sha'],gap_before=gap(before),gap_after=gap(s),
                lb=s['lb'],ub=s['ub'],blocks=len(visited),
                search_seconds=sum(h['seconds'] for h in log['blocks']),workers=log['workers'],
                best=i,mean=mu,cvar=t)


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--workers',type=int,default=2)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--check',action='store_true')
    g.add_argument('--summary',action='store_true',help='aggregate saved runs without rerunning searches')
    p.add_argument('--sizes',type=int,nargs='+',default=SIZES,choices=SIZES)
    a = p.parse_args()
    table = []
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in SEEDS:
                d = one(a.out,n,seed,pool,a.check,a.workers,a.summary)
                if d:
                    table.append(d)
    if tuple(a.sizes) == SIZES and table:
        buf = io.StringIO()
        writer = csv.DictWriter(buf,table[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)
        dest = a.out/'supplement.csv'
        if a.check:
            assert dest.read_bytes() == buf.getvalue().encode()
        else:
            dest.write_bytes(buf.getvalue().encode())
    print('PASS',len(table),'supplementary cases')


if __name__ == '__main__':
    main()
