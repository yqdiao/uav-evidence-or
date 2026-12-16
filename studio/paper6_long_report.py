"""Replay independent-layout full runs. All reported gaps are fractions in CSV."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from mixed_master import Master
from paper6_long import OUT, ROOT, RACE, SIZES, SEEDS, frozen, read, pf
from verify_frontier import close, ru, csvrows


def gap(q):
    assert 0 <= q['lb'] <= q['ub'] + 1e-7 and q['ub'] > 0
    return (q['ub'] - q['lb']) / q['ub']


def audit(folder, seed, n):
    path = folder / f'long_{seed}_{n}.json.gz'
    x = read(path)
    c = frozen(seed, n)
    assert x['sha'] == pf.canonical_hash(c) == pf.canonical_hash(x['instance'])
    assert x['preset'] == 'full' and x['risk'] == [.9, .5, 0.] and x['mode'] == 'limited'
    pf.validate(c)
    short = json.loads((RACE / f'full_{seed}_{n}.json').read_bytes())
    assert short['budget'] == 6 and short['seed'] == seed and short['n'] == n
    m = Master(c['kinds'], c['capacity'], [w['p'] for w in c['winds']])
    assert [list(z) for z in m.homes] == x['homes'] and len(x['trace']) == len(m.homes) == 24
    routes, stages, counts = {}, [], Counter()
    checks = Counter()

    def check_rows(i, rows, phase):
        z = m.homes[i]
        for o, (w, r) in enumerate(zip(c['winds'], rows, strict=True)):
            args = c['pts'], c['bases'], z, c['kinds'], w
            assert o == r['o'] and r['lb'] <= r['ub'] + 1e-7
            if 'plan' in r:
                close(pf.bp.verify(*args, r['plan']), r['ub'])
                checks['plans'] += 1
                if (i, o) not in routes or r['ub'] < routes[i, o][0]:
                    routes[i, o] = r['ub'], r['plan']
            assert routes[i, o][0] <= r['ub'] + 1e-8
            if r.get('affine'):
                a = r['affine']
                close(a['constant'] + sum(a['coef'][k][j] for k, j in enumerate(z)), a['lower'])
                assert a['lower'] <= r['ub'] + 1e-7
                checks['affine'] += 1
            if phase == 'base':
                assert i == r['i']
                close(max(r['base_lb'], r['affine']['lower']), r['lb'])
            if phase in ('base', 'polish', 'price', 'generate', 'lift'):
                continue

            def bound(v):
                u = v.get('witness')
                if not u:
                    return float('-inf')
                assert len(u['dual']) == n+3 and len(u['low']) == 3 and min(u['dual'][n:]) >= 0
                close(sum(u['dual'][n:]), .07)
                checks['witness'] += 1
                return sum(u['dual'][:n]) + sum(u['low']) - 1.e-7

            cert = max(m.theta[i, o], bound(r))
            if 'children' in r:
                assert len(r['children']) == 2
                child = []
                for inc, v in enumerate(r['children']):
                    if v.get('infeasible'):
                        k, idx = r['split']
                        reachable = set()
                        for l, j in enumerate(z):
                            t, B = pf.mix.matrix(c['pts'], [c['bases'][j]], w, c['kinds'][l])
                            reachable.update(b for b in range(n) if
                                             (b != idx or ((k == l) == bool(inc))) and
                                             t[n, b] + t[b, n] <= B + 1.e-9)
                        assert len(reachable) < n
                        continue
                    assert v['lb'] <= max(cert, bound(v)) + 1.e-8
                    child.append(v['lb'])
                cert = max(cert, min(child))
                checks['branches'] += 1
            for t in r.get('trials', []):
                if not t['done']:
                    assert 'lb' not in t
                    continue
                assert max(t['vis']) <= t['limit']
                if 'plan' in t:
                    close(t['ub'], pf.bp.verify(*args, t['plan']))
                assert t['lb'] <= t['target'] + 1.e-8
                close(t['lb'], t.get('ub', t['target']) - 1.e-7)
                cert = max(cert, t['lb'])
                checks['joins'] += 1
            assert r['lb'] <= cert + 1.e-8, (phase, i, o, r['lb'], cert)

    def snapshot(name, blocks, seconds, ref=None):
        q = m.optimize()
        if ref is not None:
            for k in ('lb', 'ub'):
                close(q[k], ref[k])
        if stages:
            assert q['lb'] >= stages[-1]['lb'] - 1e-8 and q['ub'] <= stages[-1]['ub'] + 1e-8
        counts[name] += blocks
        stages.append(dict(n=n, seed=seed, step=len(stages)+1, phase=name, blocks=blocks,
                           seconds=seconds, lb=q['lb'], ub=q['ub'], gap=gap(q), best=q['best']))
        return q

    for h, b in zip(x['trace'], x['batches'], strict=True):
        q = m.optimize()
        i = h['chosen']
        assert i not in m.visited
        close(q['lb'], h['lb'])
        for field in ('value', 'bound'):
            close(q['lb'], h['stamp'][field])
        check_rows(i, b, 'base')
        m.apply(i, b)
    initial = snapshot('base', 24, x['trace'][-1]['seconds'], x['first_result'])
    for h in x['extra']:
        for k in ('lb', 'ub'):
            close(m.optimize()[k], h['before'][k])
        check_rows(h['i'], h['rows'], 'polish')
        m.refine(h['i'], h['rows'])
    snapshot('polish', len(x['extra']), sum(h['seconds'] for h in x['extra']))
    for a in x['passes']:
        for h in a['extra']:
            check_rows(h['i'], h['rows'], a['name'])
            m.refine(h['i'], h['rows'])
        q = snapshot(a['name'], len(a['extra']), a['seconds'], a['result'])
        if a['name'] == 'lift':
            mid = q
    expected = dict(base=24, polish=6, price=6, generate=8 if n <= 30 else 4,
                    lift={20:14, 30:10, 50:7, 100:5}[n], boost={20:18, 30:14, 50:8, 100:5}[n],
                    join={20:8, 30:9}.get(n, 0), move=5, transfer=6, shuffle=22,
                    focus={20:0, 30:8, 50:7, 100:6}[n])
    assert all(counts[k] == v for k, v in expected.items()), counts
    assert len(routes) == 24*30 and len(m.upper) == 24
    for i, losses in m.upper.items():
        for o, loss in enumerate(losses):
            close(loss, routes[i, o][0])
    for k in ('lb', 'ub'):
        close(q[k], x['result'][k])
    close(m.milp()['value'], q['lb'])
    close(x['final']['value'], q['lb'])
    i = q['best']
    mu, tail = ru(m.upper[i], c['winds'], .9)
    close(mu + .5*tail, q['ub'])
    assert max(q['lb'], short['lb']) <= min(q['ub'], short['ub']) + 1.e-7
    policy = dict(n=n, seed=seed, sha=x['sha'], home_zero_based=m.homes[i],
                  plans=[routes[i, o][1] for o in range(30)], losses=m.upper[i])
    row = dict(n=n, seed=seed, sha=x['sha'], gap6=gap(short), base_gap=gap(initial),
               lift_lb=mid['lb'], lift_ub=mid['ub'], lift_gap=gap(mid), lb=q['lb'], ub=q['ub'],
               gap=gap(q), mean=mu, cvar=tail, home=' '.join(str(j+1) for j in m.homes[i]),
               seconds=x['wall'], workers=x['workers'], status=x['status'],
               blocks=sum(counts.values()), **{k:checks[k] for k in ('plans','affine','witness','branches','joins')},
               archive_sha256=sha256(path.read_bytes()).hexdigest())
    return row, stages, policy


def summarize(rows):
    prior = csvrows(ROOT/'advances', 'bounds')
    for n in SIZES:
        group = [d for d in rows if d['n'] == n]
        old = [float(d['gap']) for d in prior if int(d['n']) == n]
        assert len(old) == len(group) == 5
        gaps = [d['gap'] for d in group]
        target = .05 if n <= 30 else .10
        yield dict(n=n, development=mean(old), gap6=mean(d['gap6'] for d in group),
                   lift_gap=mean(d['lift_gap'] for d in group), gap=mean(gaps), minimum=min(gaps),
                   maximum=max(gaps), target=target, below=sum(g < target for g in gaps),
                   pooled=mean(old+gaps), mean_seconds=mean(d['seconds'] for d in group),
                   mean_lb=mean(d['lb'] for d in group), mean_ub=mean(d['ub'] for d in group))


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    cli = argparse.ArgumentParser()
    cli.add_argument('--out', type=Path, default=OUT)
    cli.add_argument('--partial', action='store_true', help='inspect completed cells without writing')
    cli.add_argument('--check', action='store_true', help='compare generated summaries byte-for-byte')
    a = cli.parse_args()
    rows, stages, policies = [], [], []
    for n in SIZES:
        for seed in SEEDS:
            if a.partial and not (a.out / f'long_{seed}_{n}.json.gz').exists():
                continue
            d, steps, p = audit(a.out, seed, n)
            print(n, seed, *(round(d[k]*100, 4) for k in ('gap6', 'lift_gap', 'gap')), flush=True)
            rows.append(d)
            stages.extend(steps)
            policies.append(p)
    if a.partial:
        return
    def save(filename, data):
        file = a.out / filename
        if a.check:
            assert file.read_bytes() == data, filename
        else:
            file.write_bytes(data)
    import io
    for name, table in [('bounds', rows), ('stages', stages), ('means', list(summarize(rows)))]:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, table[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)
        save(name+'.csv', buf.getvalue().encode())
    save('policies.json', (json.dumps(policies, allow_nan=False)+'\n').encode())
    print('PASS', len(rows), 'instances,', sum(r['plans'] for r in rows), 'plan checks')


if __name__ == '__main__':
    main()
