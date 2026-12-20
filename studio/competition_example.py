"""Exact fixed-trajectory replay for a small finite deployment master (stdlib).

Run python3 -B competition_example.py. Each Cut supplies scenario lower bounds
evaluated at all deployments in the same order as the rows of the base matrix.
A group may contain multiple cuts. This script never generates pricing cuts.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import combinations
from math import comb


@dataclass(frozen=True)
class Cut:
    group: str
    scenario: int  # zero based
    values: tuple


def risk(loss, p, alpha="0.9", lam="0.5"):
    """Return mean, upper CVaR, normalized tail weights, and mean + lam * CVaR."""
    loss, p = (tuple(F(str(v)) for v in row) for row in (loss, p))
    alpha, lam = F(str(alpha)), F(str(lam))
    if len(loss) != len(p) or sum(p) != 1 or min(p) <= 0:
        raise ValueError("positive probabilities summing to one required")
    if not 0 <= alpha < 1 or lam < 0:
        raise ValueError("invalid risk parameters")
    mean = sum(x * a for x, a in zip(loss, p))
    mass = left = 1 - alpha
    q = [F(0)] * len(loss)
    # Ties are filled in input order. The tail value is unique even if q is not.
    for j in sorted(range(len(loss)), key=lambda j: -loss[j]):
        take = min(p[j], left)
        q[j] = take / mass
        left -= take
        if not left:
            break
    cvar = sum(x * a for x, a in zip(loss, q))
    return dict(mean=mean, cvar=cvar, q=tuple(q), value=mean + lam * cvar)


def replay(base, p, cuts, alpha="0.9", lam="0.5", truth=None):
    """Rebuild the pointwise envelope and re-optimize over all deployments.

    If supplied, truth must be the exact recourse matrix, not a feasible UB.
    Otherwise input bounds are assumed valid. All inputs must share one model.
    """
    low = [[F(str(x)) for x in row] for row in base]
    if not low or any(len(row) != len(p) for row in low):
        raise ValueError("bad deployment-by-scenario matrix")
    for cut in cuts:
        j = cut.scenario
        if not 0 <= j < len(p) or len(cut.values) != len(low):
            raise ValueError("bad cut dimension")
        for row, x in zip(low, cut.values):
            row[j] = max(row[j], F(str(x)))
    if truth is not None:
        if len(truth) != len(low) or any(len(row) != len(p) for row in truth):
            raise ValueError("bad truth dimension")
        if any(x > F(str(y)) for a, b in zip(low, truth) for x, y in zip(a, b)):
            raise ValueError("a claimed lower bound exceeds true recourse")
    rows = [risk(row, p, alpha, lam) for row in low]
    lb = min(row["value"] for row in rows)
    return dict(lb=lb, rows=rows, low=low,
                active=tuple(i for i, row in enumerate(rows) if row["value"] == lb))


def attribute(base, p, cuts, alpha="0.9", lam="0.5", truth=None):
    """Exact group Shapley and leave-one-group-out effects; small group sets only."""
    cuts = tuple(cuts)
    names = tuple(dict.fromkeys(c.group for c in cuts))
    n = len(names)
    if n > 12:
        raise ValueError("group the cuts into at most 12 families before exact replay")
    values = {}
    for k in range(n + 1):
        for group in combinations(names, k):
            selected = frozenset(group)
            keep = [c for c in cuts if c.group in selected]
            values[selected] = replay(base, p, keep, alpha, lam, truth)["lb"]
    full = frozenset(names)
    delta = values[full] - values[frozenset()]
    leave = {g: values[full] - values[full - {g}] for g in names}
    shares = {
        g: sum((values[s | {g}] - v) / (n * comb(n - 1, len(s)))
               for s, v in values.items() if g not in s)
        for g in names
    }
    if sum(shares.values()) != delta or any(v < 0 for v in shares.values()):
        raise ArithmeticError("invalid accounting")
    return dict(values=values, lift=delta, leave_out=leave, shapley=shares)


def example():
    p = ("0.80", "0.15", "0.05")
    base = (("2.625", 4, 6), ("2.75", 5, 1), (3, 4, 6))
    truth = ((3, 7, 6), (3, 5, 7), (3, 4, 7))
    cuts = (Cut("P1", 1, (7, 5, 4)), Cut("P2", 2, (5, 7, 5)), Cut("D", 2, (5, 1, 7)))
    individual = attribute(base, p, cuts, truth=truth)
    grouped = tuple(Cut("P" if c.group.startswith("P") else "D", c.scenario, c.values)
                    for c in cuts)
    families = attribute(base, p, grouped, truth=truth)
    print("Retained      A       B       C      LB   minimizers")
    for group, lb in individual["values"].items():
        row = replay(base, p, [c for c in cuts if c.group in group], truth=truth)
        label = "+".join(c.group for c in cuts if c.group in group) or "none"
        print(f"{label:9s}", *(f"{float(r['value']):7.3f}" for r in row["rows"]),
              f"{float(lb):7.3f}", "".join("ABC"[i] for i in row["active"]))
    for result in (individual, families):
        for key in ("leave_out", "shapley"):
            print(key, {g: str(x) for g, x in result[key].items()})
    start = replay(base, p, (), truth=truth)
    finish = replay(base, p, cuts, truth=truth)
    assert start["active"] == (0, 1) and finish["active"] == (2,)
    assert start["rows"][0]["q"] == (0, F(1, 2), F(1, 2))
    assert finish["rows"][0]["q"] == (0, 1, 0)
    assert start["rows"][1]["q"] == (0, 1, 0)
    assert finish["rows"][1]["q"] == (0, F(1, 2), F(1, 2))
    assert all(v == start["lb"] for s, v in individual["values"].items() if len(s) <= 1)
    assert individual["values"][frozenset(("P1", "P2"))] == F("5.8")
    assert finish["lb"] == replay(truth, p, ())["lb"] == F("6.1")
    assert individual["shapley"] == dict(P1=F(".25"), P2=F(".25"), D=F(".10"))
    assert families["shapley"] == dict(P=F(".45"), D=F(".15"))
    assert sum(individual["leave_out"].values()) == F("1.5")
    assert families["leave_out"] == dict(P=F(".6"), D=F(".3"))
    assert attribute(base, p, cuts, lam=0)["lift"] == F(".30")
    assert attribute(base, p, reversed(cuts))["shapley"] == individual["shapley"]
    print("Verified exact rational identities.")


if __name__ == "__main__":
    example()
