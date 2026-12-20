"""Independent replay of studio/joint/trial.cjs. From studio/joint:

  python3 -B audit.py --inputs-only --screen
  python3 -B audit.py ../../../tmp/joint-v1/log --limits 15 --reps 1
  python3 -B audit.py records.jsonl.gz --screen

The default requires all 216 runs. Filters specify a smaller Cartesian design.
Only common starts and terminal records contain routes. A checkpoint is not an
independent run. --screen uses NumPy to rebuild the initial lower bound for
every deployment. Use --evidence DIR to verify each archived proof's event count.
This audit does not recompute search lower bounds or prove CPU exclusivity.
"""
import argparse
from collections import defaultdict
from itertools import combinations
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
LIMITS = (15, 60, 120)
MODES = ('deficit', 'joint', 'staticJ')
REPS = (1,2,3)
SEEDS = (1107244190, 1374428375, 1623255728, 1855207590)
CASES_SHA = '7febec0685b118c3a08a1d0c6428112e462255b83e1470ec34686f72eea97f29'
START_SHA = '093c1aee0772e79d6e2aca560f022c419d942f1c90b7eaa2d80a53516614e3d2'
EPS = 1e-7
FLEET = ((15, 14.4), (15, 14.4), (18, 9.6), (18, 9.6))


def require(test, why):
    if not test:
        raise ValueError(why)


def close(x, y, field, tol=EPS):
    if x is None or y is None:
        require(x is y, f'{field}: {x} != {y}')
    else:
        require(abs(x-y) <= tol, f'{field}: {x} != {y}')


def inputs(screen=False):
    raw = (HERE / 'cases.json').read_bytes()
    data = json.loads(raw)
    require(hashlib.sha256(raw).hexdigest() == CASES_SHA, 'changed cases.json')
    raw = (HERE / 'start.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == START_SHA, 'changed start.json')
    starts = json.loads(raw)
    print('cases.json SHA-256', CASES_SHA)
    print('start.json SHA-256', START_SHA)
    bases, winds, cases = data['bases'], data['winds'], data['cases']
    require(len(bases) == 12 and len(winds) == 30 and len(cases) == len(starts) == 8,
            'input dimensions')
    close(math.fsum(w['p'] for w in winds), 1., 'probability mass', 1e-12)
    require(all(w['p'] > 0 and math.hypot(w['u'], w['v']) <= 10 for w in winds), 'wind domain')
    layouts, target_sets = set(), set()
    for i, case in enumerate(cases):
        nodes = case['nodes']
        sha = hashlib.sha256(json.dumps(nodes, sort_keys=True).encode()).hexdigest()
        require(case['sha'] == sha, f'layout {i} SHA')
        require(case['n'] == len(nodes) == len({n['id'] for n in nodes}) == 100, 'node IDs')
        require([sum(n['zone'] == j for n in nodes) for j in range(4)] == [40,25,15,20], 'zones')
        layouts.add((case['design'], case['seed']))
        target_sets.add(frozenset(n['id'] for n in nodes))
        # Match the input transformation in trial.cjs (JS ties go toward +infinity).
        def mm(x):
            return math.floor(x * 1000 + .5) / 1000
        case['xy'] = [(mm((n['lon']-113.53)*103083), mm((n['lat']-22.18)*111320))
                      for n in nodes]
        initial = starts[i]
        payload = {k:v for k,v in initial.items() if k != 'digest'}
        digest = hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode()).hexdigest()
        require(initial['sha'] == sha and digest == initial['digest'], f'initial record {i}')
        replay_plans(case, bases, winds, initial)
        require(0 < initial['lb'] <= initial['ub'], f'initial bounds {i}')
        case['initial'] = {k:initial[k] for k in ('digest','lb','ub')}
        if screen:
            case['screen'] = screen_start(case, bases, winds, initial)
    require(layouts == {(d, s) for d in ('random', 'cluster') for s in SEEDS}
            and len(target_sets) == 8, 'layout identity or duplicate sites')
    print('PASS eight starting deployments, 240 initial scenario plans and risk values.')
    if screen:
        print('PASS all initial deployment screens, lower bounds and first-phase deficits.')
    return data


def leg(a, b, w, speed):
    """Minutes by resolving along- and cross-track wind, independently of JS."""
    x, y = b[0]-a[0], b[1]-a[1]
    dist = math.hypot(x, y)
    if not dist:
        return 0.
    along = (x*w['u'] + y*w['v']) / dist
    cross = (x*w['v'] - y*w['u']) / dist
    return dist / (60 * (along + math.sqrt(speed*speed-cross*cross)))


def screen_start(case, bases, winds, initial):
    """Reference implementation of the coverage screen, without solver code."""
    import numpy as np
    pairs = list(combinations(range(12), 2))
    z = np.array([a+b for a in pairs for b in pairs if set(a).isdisjoint(b)])
    require(z.shape == (2970,4), 'enumeration')
    xy = np.array(case['xy']+bases)
    dx, dy = (xy[None,:,:]-xy[:,None,:]).transpose(2,0,1)
    dist = np.hypot(dx, dy)
    den = np.where(dist > 0, dist, 1.)
    speed = np.array([15.,18.])[:,None,None]
    endurance = np.array([14.4,9.6])[:,None,None]
    low, prior = [], []
    for w in winds:
        along = (w['u']*dx+w['v']*dy)/den
        cross = (w['v']*dx-w['u']*dy)/den
        t = dist/(60*(along+np.sqrt(speed**2-cross**2)))
        # A depot edge is counted in full, an inter-target edge at both ends.
        target = t[:,:100,:100].min(axis=0)/2
        np.fill_diagonal(target, np.inf)
        go, back = t[:,100:,:100], t[:,:100,100:].transpose(0,2,1)
        def best(x):
            return np.minimum(np.minimum(x[0,z[:,0]], x[0,z[:,1]]),
                              np.minimum(x[1,z[:,2]], x[1,z[:,3]]))
        inc = np.minimum(target.min(axis=0), best(go))
        out = np.minimum(target.min(axis=1), best(back))
        total = (inc+out).sum(axis=1)
        reach = go+back <= endurance+1e-9
        nearest = best(np.where(reach, go+back, np.inf))
        first = best(np.where(reach, go, np.inf))
        longest = nearest.max(axis=1)
        late = np.maximum(0., first-2.).mean(axis=1)
        low.append(.015*total+.07*(np.maximum(longest,total/4)+late)-1e-7)
        prior.append(.5*longest+nearest.mean(axis=1))
    keep = np.isfinite(low).all(axis=0)
    probs = np.array([w['p'] for w in winds])
    def score(x):
        x = np.array(x).T[keep]
        # Minimise over all threshold breakpoints, including ties.
        excess = np.maximum(0., x[:,None,:]-x[:,:,None])
        return (x*probs).sum(axis=1)+.5*(x+10*(excess*probs).sum(axis=2)).min(axis=1)
    bounds = score(low)
    winner = np.argmin(score(prior)+.8*bounds)
    require(z[keep][winner].tolist() == initial['z'], 'initial stationing')
    close(bounds.min(), initial['lb'], 'initial lower bound')
    h = min(initial['ub'], 1.005*initial['lb'])
    return (int(keep.sum()), int((bounds<h).sum()), float(np.maximum(h-bounds,0.).sum()))


def check_deployment(z):
    require(len(z) == len(set(z)) == 4 and all(type(j) is int and 0 <= j < 12 for j in z)
            and z[0] < z[1] and z[2] < z[3], 'deployment or base capacity')


def replay(xy, bases, z, plan, w):
    """Negative node starts a fresh battery. Each aircraft retains its own clock."""
    require(len(plan) == len(FLEET), 'missing aircraft')
    seen, returns, late, sorties = set(), [], 0., 0
    for k, seq in enumerate(plan):
        speed, endurance = FLEET[k]
        home = prev = bases[z[k]]
        t = departure = 0.
        require(not seq or seq[0] < 0, 'first departure')
        for j, node in enumerate(seq):
            require(type(node) is int and 1 <= abs(node) <= 100 and abs(node) not in seen,
                    f'repeated or invalid target {node}')
            seen.add(abs(node))
            if node < 0:
                sorties += 1
                if j:
                    t += leg(prev, home, w, speed)
                    require(t-departure <= endurance+1.01e-9, 'battery before exchange')
                    departure, prev = t, home
            point = xy[abs(node)-1]
            t += leg(prev, point, w, speed)
            late += max(0., t-2.)
            prev = point
            require(t-departure+leg(prev, home, w, speed) <= endurance+1.01e-9,
                    f'aircraft {k+1} cannot return after {node}')
        t += leg(prev, home, w, speed)
        require(t-departure <= endurance+1.01e-9, 'battery at final return')
        returns.append(t)
    require(len(seen) == 100, 'incomplete coverage')
    return .015 * sum(returns) + .07 * (max(returns) + late/100), sorties


def trace_point(row, trace):
    """Integrate a left-step gap until the checkpoint, including before the first UB."""
    end = row['budget']
    stamp, gap, area, lower, upper, first = 0., 1., 0., 0., None, None
    require(0 <= row['elapsed'] <= end and trace, 'missing or late state')
    for t, lb, ub in trace:
        require(stamp <= t <= row['elapsed'] and math.isfinite(lb) and lb >= lower-1e-8,
                'non-monotone time/lower bound')
        require(upper is None or (ub is not None and ub <= upper+1e-8), 'upper bound increased')
        area += (t-stamp) * gap
        stamp, lower, upper = t, lb, ub
        if ub is not None:
            require(0 < ub < math.inf and lb <= ub+EPS, 'crossed bounds')
            if first is None:
                first = stamp
            gap = max(0., (ub-lb)/ub)
    close(row['first'], first, 'first feasible time')
    close(row['pdi'], area + (end-stamp)*gap, 'PDI')
    close(row['gap'], None if upper is None else 100*gap, 'gap percentage')
    close(row['ub'], upper, 'UB at checkpoint')
    close(row['lb'], lower, 'LB at checkpoint')
    if upper is not None:
        require(row['complete'] > 0, 'upper bound without complete deployment')
        check_deployment(row['z'])
    counters = row['bp']
    require(counters['cutValid'] == counters['cutUnique']+counters['cutDup'] == row['cuts'],
            'cut accounting')
    require(0 <= counters['cutUseful'] <= counters['cutUnique'], 'useful cuts')


def history_check(case, end):
    """Check the published phase trajectory. A phase may close between publications."""
    history, trace = end['history'], end['trace']
    start = case['initial']
    require(history and trace and history[0][0] == trace[0][0], 'initial publication missing')
    close(trace[0][1], start['lb'], 'initial LB')
    close(trace[0][2], start['ub'], 'initial UB')
    _, closed, horizon, deficit, width, eligible, reclaimed = history[0]
    require(closed == width == reclaimed == 0, 'nonempty initial counters')
    close(horizon, min(start['ub'],1.005*start['lb']), 'initial objective threshold')
    if 'screen' in case:
        require(eligible == case['screen'][1], 'initial competitive deployments')
        close(deficit, case['screen'][2], 'initial cumulative deficit')
    j = 0
    prev = history[0]
    for rec in history:
        t, closed, h, d, width, active, reclaimed = rec
        require(all(type(k) is int and k >= 0 for k in (closed,width,active,reclaimed))
                and 0 < h < math.inf and 0 <= d < math.inf, 'invalid phase observation')
        require(prev[0] <= t <= end['elapsed'] and prev[1] <= closed and prev[6] <= reclaimed,
                'phase time or counters decreased')
        if closed == prev[1]:
            require(h == prev[2] and d <= prev[3]+EPS and active <= prev[5],
                    'target changed or deficit increased within a phase')
        else:
            require(h >= prev[2]-EPS, 'phase target decreased')
        if j < len(trace) and trace[j][0] == t:
            j += 1
        lb = trace[j-1][1]
        shortage = max(0., h-lb)
        require(h <= 1.005*lb+EPS and shortage-EPS <= d <= active*shortage+EPS
                and (d > 0) == (active > 0), 'deficit inconsistent with minimum bound')
        require(active <= 2970 and width <= 64, 'counts exceed deployment or support limits')
        prev = rec
    require(j == len(trace), 'bound trace has unpublished timestamps')


def checkpoint(row):
    b = row['bp']
    keys = ('closed','horizon','deficit','width','eligible','reclaimed')
    require(row['history'][-1] == [row['elapsed']]+[b[k] for k in keys], 'stale phase state')
    require(b['supportRows'] <= b['received'] <= b['supportCalls'], 'support accounting')
    require(0 <= b['reclaimedUpper'] <= b['reclaimed'], 'reclamation accounting')
    require(0 <= b['coverage'] <= 1+EPS, 'coverage fraction')
    require(b['trees'] <= sum(b['w'+str(w)] for w in (8,16,32,64)) <= row['dispatch'],
            'support width accounting')
    require(all(math.isfinite(b[k]) and b[k] >= 0 for k in
                ('pricedMass','treeMass','branchMass','subsetMass','upperMs','lowerMs')),
            'negative deficit reductions or timings')
    # The improvement in a batch is first assigned to LB at the old UB, then
    # to UB at the new LB. Both terms are expressed in percentage points.
    start = row['initial']
    gain = 100*(row['lb']/row['ub']-start['lb']/start['ub'])
    close(b['winLower']+b['winUpper'], gain, 'gap decomposition')


def audit_run(data, key, rows, evidence=None):
    mode, limit, rep, i = key
    case = data['cases'][i]
    marks = [t for t in (5,15,30,60,90,120) if t <= limit]
    rows = sorted(rows, key=lambda r: r['budget'])
    require([r['budget'] for r in rows] == marks, 'missing or duplicate checkpoints')
    end = rows[-1]
    slot = LIMITS.index(limit)
    phase = (MODES.index(mode) - i - (rep-1) - slot) % 3
    position = 3-phase if slot == 1 else 1+phase
    require(type(end['proofEvents']) is int and end['proofEvents'] >= 0, 'proof count')
    require(all('proofEvents' not in r for r in rows[:-1]), 'unexpected intermediate proof')
    if evidence is not None:
        path = evidence / ('-'.join(map(str,key))+'.json.gz')
        with gzip.open(path, 'rt', encoding='utf8') as f:
            events = json.load(f)
        require(isinstance(events, list) and len(events)==end['proofEvents'], 'evidence length')
        del events
    history_check(case, end)
    cpu_seconds = 0.
    for row in rows:
        require(all(row[f] == case[f] for f in ('sha','seed','design')), 'wrong case')
        require(row['initial'] == case['initial'], 'different common start')
        require(row['effectiveCpu'] == row['cpu'] == str((i+3*(rep-1)+slot)%8), 'CPU assignment')
        require(row['position'] == position, 'mode order')
        require(cpu_seconds <= row['cpuSec'] < math.inf, 'non-monotone CPU time')
        cpu_seconds = row['cpuSec']
        require(row['trace'] == [p for p in end['trace'] if p[0] <= row['budget']],
                'inconsistent checkpoint trace')
        require(row['history'] == [p for p in end['history'] if p[0] <= row['budget']],
                'inconsistent checkpoint history')
        checkpoint(row)
        trace_point(row, row['trace'])
    require(math.isfinite(end['callback']) and end['callback'] >= end['finished'] >= end['elapsed'],
            'clock order')
    b = end['bp']
    if 'near' in b and 'rows' in b:
        require(1 <= b['near'] <= b['rows'] <= 2970, 'near-optimal deployment counts')
        if 'screen' in case:
            require(b['rows'] == case['screen'][0], 'screened deployment count')
    if end['finished'] <= limit:
        close(end['elapsed'], end['finished'], 'terminal elapsed')
    # If a late final callback changes the incumbent, trial.cjs has not logged
    # the other deployment. Refuse to silently certify the earlier solution.
    close(end['verifiedUB'], end['ub'], 'in-budget vs terminal UB')
    value, expected, cvar, sorties = replay_plans(case, data['bases'], data['winds'], end)
    gap = 100 * max(0., (value-end['lb'])/value)
    close(gap, end['gap'], 'terminal gap')
    return dict(gap=gap, lb=end['lb'], ub=value, expected=expected, cvar=cvar,
                sorties=sorties, points=len(rows), late=end['finished'] > limit,
                callback_late=end['callback'] > limit, first=end['first'], pdi=end['pdi'],
                cpu=end['cpuSec'], events=end['proofEvents'])


def replay_plans(case, bases, winds, end):
    check_deployment(end['z'])
    require(len(end['plans']) == len(end['loss']) == 30, 'scenario count')
    losses, sorties = [], 0
    for j, w in enumerate(winds):
        loss, count = replay(case['xy'], bases, end['z'], end['plans'][j], w)
        close(loss, end['loss'][j], f'wind {j} loss')
        losses.append(loss)
        sorties += count
    weighted = [(w['p'], x) for w, x in zip(winds, losses)]
    expected = math.fsum(p*x for p, x in weighted)
    # Evaluate the convex CVaR expression at all possible threshold breakpoints.
    cvar = min(t + 10*math.fsum(p*max(0., x-t) for p, x in weighted) for t in losses)
    # Also split the top 10% by empirical counts, including the threshold atom.
    # The source probabilities are rounded exactly to multiples of 1/5000.
    left, tail = 500, 0.
    for prob, x in sorted(weighted, key=lambda pair: -pair[1]):
        freq = round(prob * 5000)
        close(freq/5000, prob, 'wind frequency', 1e-12)
        take = min(freq, left)
        tail += take * x
        left -= take
    require(left == 0, 'missing wind mass')
    close(cvar, tail/500, 'CVaR under discrete tail splitting')
    value = expected + .5*cvar
    close(value, end['ub'], 'replayed upper bound')
    return value, expected, cvar, sorties


def read_logs(path, modes, limits, reps, indices=range(8)):
    runs = defaultdict(list)
    paths = sorted(path.iterdir()) if path.is_dir() else [path]
    for f in paths:
        if path.is_dir():
            if not f.is_file() or f.name.startswith('.'):
                continue
            m, sec, rep, ix = f.name.split('-')
            filekey = (m, int(sec), int(rep), int(ix))
            if m not in modes or int(sec) not in limits or int(rep) not in reps or int(ix) not in indices:
                continue
            require(f.stat().st_size, f'{f} empty')
        with (gzip.open if f.suffix == '.gz' else open)(f, 'rt', encoding='utf-8') as stream:
            for j, line in enumerate(stream, 1):
                r = json.loads(line)
                m, sec, rep, ix = key = tuple(r[k] for k in ('mode','limit','rep','index'))
                require(not path.is_dir() or key == filekey, f'{f}:{j} wrong log name')
                require(m in MODES and sec in LIMITS and rep in REPS and ix in range(8),
                        f'{f}:{j} invalid run')
                if m in modes and sec in limits and rep in reps and ix in indices:
                    runs[key].append(r)
    require(runs, 'no matching records')
    expected = {(m,t,r,i) for m in modes for t in limits for r in reps for i in indices}
    require(set(runs) == expected, f'missing runs {sorted(expected-set(runs))[:12]}')
    return runs


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('path', type=Path, nargs='?', default=HERE/'records.jsonl.gz')
    p.add_argument('--modes', nargs='+', choices=MODES, default=MODES)
    p.add_argument('--limits', type=int, nargs='+', choices=LIMITS, default=LIMITS)
    p.add_argument('--reps', type=int, nargs='+', choices=REPS, default=REPS)
    p.add_argument('--evidence', type=Path, help='also check compressed proof event counts')
    p.add_argument('--indices', type=int, nargs='+', choices=range(8), default=range(8))
    p.add_argument('--screen', action='store_true', help='recompute all initial bounds using NumPy')
    p.add_argument('--inputs-only', action='store_true', help='skip trial logs')
    args = p.parse_args()
    data = inputs(args.screen)
    if args.inputs_only:
        return
    runs = read_logs(args.path, args.modes, args.limits, args.reps, args.indices)
    results = {}
    for key, rows in sorted(runs.items()):
        try:
            results[key] = audit_run(data, key, rows, args.evidence)
        except Exception as exc:
            raise ValueError(f'{key}: {exc}') from exc
    for index in args.indices:
        rows = [v for k,v in results.items() if k[3] == index]
        require(max(r['lb'] for r in rows) <= min(r['ub'] for r in rows)+EPS, 'cross-run bound conflict')
    print('mode    limit runs   mean_UB    mean_E mean_CVaR   gap_pct   first_s     PDI_s     CPU_s')
    for m,t in sorted({k[:2] for k in results}):
        rows = [v for k,v in results.items() if k[:2] == (m,t)]
        print(f'{m:9} {t:3d} {len(rows):4d}', *(f'{mean(v[f] for v in rows):9.5f}'
              for f in ('ub','expected','cvar','gap','first','pdi','cpu')))
    count = lambda field: sum(v[field] for v in results.values())
    print(f"PASS {len(results)} runs, {count('points')} checkpoints, "
          f"{30*len(results)} terminal scenario plans, {count('sorties')} sorties.")
    print(f"Past limit: {count('late')} solver finishes, {count('callback_late')} callbacks.")
    print(f"Reported proof events: {count('events')}. Archive counts checked: {bool(args.evidence)}.")
    print("Initial plan construction excluded. CPU time sampled at logging, not at checkpoint.")
    print("No independent proof of search LB, intermediate plans or physical CPU exclusivity.")


if __name__ == '__main__':
    main()
