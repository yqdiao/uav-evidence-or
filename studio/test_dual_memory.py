"""Run from studio with python3 -B test_dual_memory.py (two short AAB solves)."""
import json
import unittest

import numpy as np

import anytime
import cooperative
from dual_memory import DualMemory


class MemoryTests(unittest.TestCase):
    def test_interactive_limits(self):
        for sec in (0, -1, 120.5, 121, 300, float('nan')):
            for mode in ('dual', 'search6', 'joint4', 'risk'):
                with self.assertRaises(ValueError):
                    cooperative.run(dict(mode=mode, seconds=sec), None)
        self.assertEqual(max(cooperative.INTERACTIVE_SECONDS), 120)

    def test_local_map(self):
        import server
        for name in ('highs.js', 'highs.wasm', 'kernel.wasm', 'solver.js',
                     'held.json', 'joint.json', 'portfolio.json', 'elite.json', 'audit.json', 'solver_audit.js'):
            path, _ = server.files['/scene/map/' + name]
            self.assertTrue((server.STATIC / path).is_file())

    def test_memory_isolation_and_envelope(self):
        c, b, *_ = cooperative.checkpoint(4253, 30)
        m, plans, starts = anytime.prepare(c, b, .5)
        theta = m.theta.copy()
        pool = DualMemory(m, plans, b, cut_limit=2)
        self.assertEqual(pool.summary()['cuts'], 2 * len(m.p))
        self.assertEqual(pool.elites[0], m.optimize()['best'])
        i = pool.elites[0]
        donors = pool.donors(i, 0, 0)
        self.assertTrue(donors)
        v, dual, _ = next(iter(pool.cuts[0].values()))
        row = next(r[0] for r in b if tuple(r[0]['affine']['dual']) == dual)
        # Replaying an existing affine row cannot strengthen or lower the bound.
        pool.record_cut(0, row['affine'], c['n'], theta[:, 0], 0)
        self.assertEqual(pool.summary()['duplicates'], 1)
        self.assertEqual(pool.summary()['effective'], 0)
        self.assertTrue(np.array_equal(theta, m.theta))
        other = DualMemory(m, plans, b, cut_limit=2)
        self.assertEqual(other.summary()['duplicates'], 0)
        self.assertEqual(pool.cuts[1].keys(), other.cuts[1].keys())

    def test_solves(self):
        for seed, n in ((4253, 30), (360007, 100)):
            events = []
            result = cooperative.run(dict(seed=seed, n=n, lam=.5, mode='dual', seconds=4), events.append)
            trace = [e for e in events if e['type']=='step']
            self.assertEqual(trace[-1]['memory'], result['memory'])
            self.assertTrue(0 < result['elapsed'] <= 4)
            for a, b in zip(trace, trace[1:]):
                self.assertLessEqual(a['lb'], b['lb'] + 1e-8)
                self.assertGreaterEqual(a['ub'] + 1e-8, b['ub'])
                self.assertLessEqual(b['lb'], b['ub'] + 1e-7)
            self.assertTrue(result['memory']['donors'])
            self.assertTrue(result['memory']['generated'])
            self.assertEqual(len(trace), len(result['updates']) + 1)
            json.dumps(result, allow_nan=False)
            print(seed, n, result['elapsed'], trace[0]['gap'], trace[-1]['gap'], result['memory'], flush=True)


if __name__ == '__main__':
    unittest.main()
