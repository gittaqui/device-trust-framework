"""Exact synthetic counterexample: shared budgets invalidate fixed-rate reweighting."""
from fractions import Fraction as F
from itertools import product
import csv
import sys

BASE = F(2, 5)
HARM = F(10)
PREVALENCES = (F(1, 100), F(1, 20), F(1, 5), BASE, F(3, 5))
# Labels: 0 legitimate, 1 unsafe. Observable priority: 0 low, 1 high.
HIGH = (F(1, 4), F(3, 4))
# P(recovered evidence leads to ALLOW | label, observable priority).
ALLOW = ((F(1, 2), F(1)), (F(1, 2), F(1, 4)))


def worlds(p):
    """Two iid endpoints, with a potential decision hidden until acquisition."""
    states = list(product(range(2), repeat=3))
    def mass(state):
        y, g, a = state
        r = HIGH[y]
        t = ALLOW[y][g]
        return (p if y else 1-p) * (r if g else 1-r) * (t if a else 1-t)
    for pair in product(states, repeat=2):
        yield pair, mass(pair[0]) * mass(pair[1])


def select(groups, prefer_high):
    # Deterministic index tie-break; iid endpoint order is exchangeable.
    return max(range(2), key=lambda i: groups[i] if prefer_high else -groups[i])


def enumerate_rates(p, prefer_high):
    mass = F(0)
    counts = [F(0), F(0)]
    spend = F(0)
    direct_loss = F(0)
    for pair, prob in worlds(p):
        mass += prob
        idx = select(tuple(s[1] for s in pair), prefer_high)
        spend += prob
        y, _, a = pair[idx]
        counts[y] += prob * a
        direct_loss += prob * (sum(s[0] == 0 for s in pair)
                               - (a if y == 0 else 0)
                               + (HARM*a if y == 1 else 0)) / 2
    assert mass == spend == 1  # exactly one unit per two endpoints
    rates = (counts[0] / (2*(1-p)), counts[1] / (2*p))
    assert direct_loss == loss(p, rates)
    return rates


def analytic_rates(p, prefer_high):
    q = (1-p)*HIGH[0] + p*HIGH[1]
    s_low, s_high = ((1-q)/2, 1-q/2) if prefer_high else ((1+q)/2, q/2)
    return tuple((1-r)*ALLOW[y][0]*s_low + r*ALLOW[y][1]*s_high
                 for y, r in enumerate(HIGH))


def loss(p, rates):
    return (1-p)*(1-rates[0]) + p*HARM*rates[1]


def main():
    base = {h: enumerate_rates(BASE, h) for h in (False, True)}
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['prevalence', 'policy', 'actual_safe_allow', 'actual_unsafe_allow',
                     'actual_loss', 'fixed_rate_loss', 'fixed_minus_actual'])
    for p in PREVALENCES:
        actual = {h: enumerate_rates(p, h) for h in (False, True)}
        for h, rates in actual.items():
            assert rates == analytic_rates(p, h)
            assert all(0 <= a <= 1 for a in rates)
            real, fixed = loss(p, rates), loss(p, base[h])
            if p == BASE:
                assert real == fixed
            writer.writerow([str(p), 'high_first' if h else 'low_first',
                             *(str(x) for x in (*rates, real, fixed, fixed-real))])
        if p == F(1, 20):
            assert loss(p, actual[True]) < loss(p, actual[False])
            assert loss(p, base[True]) > loss(p, base[False])


if __name__ == '__main__':
    main()
