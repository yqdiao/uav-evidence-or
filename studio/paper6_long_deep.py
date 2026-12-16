"""Optional replay of the stored pricing witnesses (does not call the LBBD driver)."""
import argparse
from collections import Counter
from pathlib import Path
import numpy as np
from paper6_long import OUT, SEEDS, SIZES, pf, read, frozen
from verify_advances import recheck
from verify_parallel import check_dual
from verify_frontier import close
from time_price import price


def check(job):
    args, ops = job
    for kind, data in ops:
        if kind == 'affine':
            a = pf.dual.bound(*args, 1, warm=data['dual'])
            close(a['lower'], data['lower'])
            assert np.max(np.abs(np.array(a['coef'])-data['coef'])) < 1e-8
        elif kind == 'time':
            close(price(data[:-1])['lb'], data[-1])
        elif kind == 'bundle':
            u, budget, result = data
            close(check_dual(args, u['dual'], u['lower'], budget), result)
        elif kind == 'walk':
            close(check_dual(args, data[0], None, None, True), data[1])
        else:
            recheck((args, [(kind, *data)]))
    return Counter(k for k, _ in ops)


def jobs(x):
    c = x['instance']
    n = c['n']
    records = {}
    witnesses = {}
    for b in x['batches']:
        i = b[0]['i']
        for o, r in enumerate(b):
            records[i, o] = r
            args = c['pts'], c['bases'], x['homes'][i], c['kinds'], c['winds'][o]
            yield args, [('affine', r['affine'])]
    for a in [dict(name='polish', extra=x['extra'])] + x['passes']:
        phase = a['name']
        for h in a['extra']:
            i = h['i']
            z = x['homes'][i]
            for o, r in enumerate(h['rows']):
                args = c['pts'], c['bases'], z, c['kinds'], c['winds'][o]
                ops = []
                old = records[i, o]
                if phase == 'polish':
                    ops.append(('affine', r['affine']))
                elif phase == 'price':
                    limit = {20:100000, 30:25000, 50:4500, 100:850}[n]
                    ops.append(('time', (c,z,i,old,limit,r['lb'])))
                elif phase in ('generate', 'lift'):
                    if 'walk' in r:
                        ops.append(('walk', (r['walk'], r['lb'])))
                    elif r['witness']:
                        budget = ({20:3500,30:1800,50:1200,100:750} if phase == 'generate'
                                  else {20:9000,30:6000,50:2800,100:1200})[n]
                        ops.append(('bundle', (r['witness'], budget, r['lb'])))
                    else:
                        close(old['lb'], r['lb'])
                else:
                    if r.get('witness'):
                        witnesses[i, o] = r['witness']
                        ops.append(('price', (r['witness'],h['budget'],None)))
                    for include, child in enumerate(r.get('children', [])):
                        if child.get('witness'):
                            k, idx = r['split']
                            ok = np.ones((3,n), bool)
                            if include:
                                ok[:,idx] = False
                            ok[k,idx] = include
                            ops.append(('price', (child['witness'],h['budget'],ok)))
                    for t in r.get('trials', []):
                        if t['done']:
                            ops.append(('join', (witnesses[i,o],t,phase=='exhaust')))
                records[i,o] = dict(old, **r)
                if ops:
                    yield args, ops


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    cli = argparse.ArgumentParser()
    cli.add_argument('--out',type=Path,default=OUT)
    cli.add_argument('--workers',type=int,default=4)
    cli.add_argument('--seeds',type=int,nargs='+',default=SEEDS,choices=SEEDS)
    cli.add_argument('--sizes',type=int,nargs='+',default=SIZES,choices=SIZES)
    a = cli.parse_args()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in a.seeds:
                x = read(a.out/f'long_{seed}_{n}.json.gz')
                assert x['sha'] == pf.canonical_hash(frozen(seed,n)) == pf.canonical_hash(x['instance'])
                counts = Counter()
                for result in pool.map(check, jobs(x), chunksize=6):
                    counts.update(result)
                print('PASS', n, seed, dict(counts), flush=True)


if __name__ == '__main__':
    main()
