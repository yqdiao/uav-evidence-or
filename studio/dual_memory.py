"""Per-request memory for the desktop AAB continuation.

The master keeps the exact pointwise cut envelope. A bounded subset of the
affine certificates is retained to choose future pricing starts. Route donors
are proposals only, even when they came from a previously verified policy.
"""
from collections import Counter, deque

import numpy as np

from mixed_master import score


class DualMemory:
    def __init__(self, master, plans, batches, elite_limit=5, cut_limit=8, generations=6):
        self.m, self.plans = master, plans
        self.elite_limit, self.cut_limit = elite_limit, cut_limit
        self.history = deque(maxlen=generations)
        self.cuts = [{} for _ in master.p]
        self.stats = dict(generated=0, duplicates=0, effective=0, globalLifts=0,
                          warmStarts=0, donors=0, replacements=0)
        self.profiles = [Counter(zip(master.kinds, z)) for z in master.homes]
        self.refresh()
        # Reuse only cuts of the verified checkpoint in this run. Never move
        # a pricing witness to a different wind or a different instance.
        for rows in batches:
            if rows[0]['i'] not in master.upper:
                continue
            for row in rows:
                self.store(row['o'], row['affine'], row['affine']['constant'])

    def refresh(self):
        rank = sorted(self.m.upper, key=lambda i: score(self.m.upper[i], self.m.p,
                                                       *self.m.risk)['value'])
        self.elites = rank[:min(3, self.elite_limit)]
        # Fill remaining slots with different aircraft/home combinations.
        options = [i for i in rank if i not in self.elites]
        while options and len(self.elites) < self.elite_limit:
            pick = max(options, key=lambda i: min(sum((self.profiles[i] - self.profiles[k]).values())
                                                  for k in self.elites))
            self.elites.append(pick)
            options.remove(pick)

    def snapshot(self, i):
        # Immutable scenario assignments, including sortie boundaries.
        return tuple(tuple(map(tuple, self.plans[i, o])) for o in range(len(self.m.p)))

    def archive(self, i, old):
        if old != self.snapshot(i):
            self.stats['replacements'] += 1
            if (i, old) not in self.history:
                self.history.appendleft((i, old))
            self.refresh()

    def target(self, step):
        # Keep the incumbent in the pool. Explore another deployment regularly.
        if len(self.elites) > 1 and step % 4 == 3:
            return self.elites[1 + (step // 4) % (len(self.elites) - 1)]
        return self.elites[0]

    def donors(self, i, o, step):
        choices = [tuple(map(tuple, self.plans[k, o])) for k in self.elites if k != i]
        retained = [routes[o] for _, routes in self.history]
        skip = tuple(map(tuple, self.plans[i, o]))
        selected = []
        for group in (choices, retained or choices):
            group = [r for r in group if r != skip and r not in selected]
            if group:
                selected.append(group[step % len(group)])
        return selected

    def store(self, o, cut, constant, lift=0.0):
        # Values are never rounded in the master. Rounding only deduplicates
        # starts in this limited working set over the finite deployment domain.
        m, bank = self.m, self.cuts[o]
        values = constant + np.asarray(cut['coef'])[np.arange(len(m.kinds)), m.indices].sum(axis=1)
        if not np.isfinite(values).all() or np.any(values > m.theta[:, o] + 1e-7):
            raise ArithmeticError('cut must be applied before caching')
        key = tuple(np.round(values, 9))
        if key in bank:
            return False
        bank[key] = (values, tuple(cut['dual']), lift)
        if len(bank) > self.cut_limit:
            def utility(k):
                v, _, gain = bank[k]
                slack = m.theta[:, o] - v
                return (np.count_nonzero(slack <= 1e-8), gain, -np.mean(slack))
            del bank[min(bank, key=utility)]
        return True

    def record_cut(self, o, answer, n, previous, lift):
        self.stats['generated'] += 1
        if not self.store(o, answer, sum(answer['dual'][:n]) - 1e-7, lift):
            self.stats['duplicates'] += 1
        if np.any(self.m.theta[:, o] > previous + 1e-8):
            self.stats['effective'] += 1
        if lift > 1e-8:
            self.stats['globalLifts'] += 1

    def pricing_start(self, i, o, local, visit):
        # Use an active witness for this target or rotate among near-active
        # alternatives on retries. Pricing will always certify the new cut.
        valid = sorted(self.cuts[o].values(), key=lambda row: -row[0][i])
        if valid and valid[0][0][i] >= self.m.theta[i, o] - 1e-8:
            u = valid[visit % min(3, len(valid))][1]
            if tuple(local) != u:
                return list(u)
        return local

    def summary(self):
        return dict(self.stats, elites=len(self.elites), history=len(self.history),
                    cuts=sum(map(len, self.cuts)))
