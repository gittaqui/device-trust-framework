"""Synthetic gross-corruption arm; run from repo root: python -m experiments.observation_error."""
import csv
import random
from pathlib import Path

import numpy as np

from src import trust_model as tm
from src.generate_synthetic_data import generate_row
from experiments.threshold_selection import select_threshold

N = 50_000
# Frozen before execution; the November 29 pilot used a different evaluation seed.
SEEDS = ((20261128, 20261130), (20261204, 20261205))
PS = (0, .01, .05, .10)
TARGETS = (.80, .85, .90)
POLICIES = ('B0', 'B1', 'B2', 'M1')
W = tm.normalize_weights(tm.DEFAULT_WEIGHTS)


def sample(seeds):
    latent, noise = map(random.Random, seeds)
    return [(generate_row(latent, i), tuple(noise.random() for _ in range(3)))
            for i in range(N)]


def raw_score(row):
    factors = {k: tm._clip(row[k]) for k in W if k not in ('threat_safety', 'anomaly_safety')}
    factors.update(threat_safety=1-tm._clip(row['threat_risk']),
                   anomaly_safety=1-tm._clip(row['anomaly_risk']))
    return sum(factors[k]*W[k] for k in factors)


def observe(rows, p):
    observed = []
    for latent, (u, t, c) in rows:
        row = dict(latent)
        if u < p:
            row.update(threat_risk=t, security_coverage=c)
        gate = tm.calculate_trust(row).hard_gate is not None
        score = raw_score(row)
        # Verify both exact threshold equality and the immediately higher float.
        if not gate:
            assert tm.calculate_trust(row, allow_threshold=score, step_up_threshold=0).decision == 'ALLOW'
            assert tm.calculate_trust(row, allow_threshold=float(np.nextafter(score, np.inf)), step_up_threshold=0).decision == 'STEP_UP'
        observed.append((row, score, gate))
    return observed


def inputs(rows, policy):
    return [(row['compliance'] if policy in ('B0', 'B1') else score,
             bool(row['safe_for_ordinary_access']), not gate or policy in ('B0', 'B2'))
            for row, score, gate in rows]


def decisions(rows, policy, threshold):
    binary = policy in ('B0', 'B1')
    out = np.array(['ALLOW' if ok and s >= threshold else
                    'STEP_UP' if ok and not binary and s >= .55 else 'DENY'
                    for s, _, ok in inputs(rows, policy)])
    if policy == 'M1':
        assert all(tm.calculate_trust(row, allow_threshold=threshold).decision == d
                   for (row, _, _), d in zip(rows, out))
    if policy == 'B0' and threshold == .5:
        assert all(tm.binary_compliance_decision(row['compliance']) == d
                   for (row, _, _), d in zip(rows, out))
    return out


def write(path, records):
    with path.open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerows(records)


def main():
    dev, ev = map(sample, SEEDS)
    safe = np.array([bool(row['safe_for_ordinary_access']) for row, _ in ev])
    scenario = np.array([row['scenario'] for row, _ in ev])
    masks = {'safe': safe, 'unsafe': ~safe, **{s: scenario == s for s in sorted(set(scenario))}}
    results = [['p', 'target', 'policy', 'threshold', 'dev_safe_allow', 'group', 'n', 'allow', 'step_up', 'deny']]
    comparisons = [['p', 'target', 'policy_a', 'policy_b', 'group', 'n', 'a_only_allow', 'b_only_allow', 'a_minus_b_pp', 'lo95_pp', 'hi95_pp']]
    rng = np.random.default_rng(20261206)
    for p in PS:
        d, e = observe(dev, p), observe(ev, p)
        dsafe = np.array([bool(row['safe_for_ordinary_access']) for row, _, _ in d])
        for target in ('fixed', *TARGETS):
            preds = {}
            for policy in POLICIES:
                binary = policy in ('B0', 'B1')
                threshold = (.5 if binary else .75) if target == 'fixed' else select_threshold(inputs(d, policy), target, floor=0 if binary else .55)
                if threshold is None:
                    results.append([p, target, policy, '', '', 'infeasible', '', '', '', ''])
                    continue
                da = float(np.mean(decisions(d, policy, threshold)[dsafe] == 'ALLOW'))
                if target != 'fixed':
                    assert da >= target
                pred = preds[policy] = decisions(e, policy, threshold)
                for group, mask in masks.items():
                    count = [int(np.sum(pred[mask] == x)) for x in ('ALLOW', 'STEP_UP', 'DENY')]
                    assert sum(count) == mask.sum()
                    results.append([p, target, policy, repr(threshold), da, group, int(mask.sum()), *count])
            for a, b in (('M1', 'B0'), ('M1', 'B1'), ('M1', 'B2'), ('B1', 'B0')):
                if a not in preds or b not in preds:
                    continue
                for group in ('safe', 'unsafe'):
                    mask = masks[group]
                    aa, bb = preds[a][mask] == 'ALLOW', preds[b][mask] == 'ALLOW'
                    n = len(aa)
                    x, y = int(np.sum(aa & ~bb)), int(np.sum(bb & ~aa))
                    # Equivalent to resampling paired IID rows for binary ALLOW differences.
                    draws = rng.multinomial(n, np.array([x, y, n-x-y])/n, size=10_000)
                    lo, hi = np.quantile(100*(draws[:, 0]-draws[:, 1])/n, [.025, .975])
                    comparisons.append([p, target, a, b, group, n, x, y, 100*(x-y)/n, lo, hi])
    out = Path('experiments')
    write(out/'observation_error_results.csv', results)
    write(out/'observation_error_pairs.csv', comparisons)


if __name__ == '__main__':
    main()
