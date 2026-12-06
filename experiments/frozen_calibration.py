"""Synthetic shift stress test: python -m experiments.frozen_calibration."""
from pathlib import Path

import numpy as np

from experiments import observation_error as oe

# Freeze before execution; reuse clean development, new independent evaluation.
DEV = oe.SEEDS[0]
EVAL = (20261207, 20261208)
TARGET = .85
BOOT = 20261209


def main():
    dev = oe.observe(oe.sample(DEV), 0)
    ev = oe.sample(EVAL)
    safe = np.array([bool(row['safe_for_ordinary_access']) for row, _ in ev])
    scenario = np.array([row['scenario'] for row, _ in ev])
    masks = {'safe': safe, 'unsafe': ~safe,
             **{s: scenario == s for s in sorted(set(scenario))}}
    dsafe = np.array([bool(row['safe_for_ordinary_access']) for row, _, _ in dev])
    thresholds = {p: oe.select_threshold(oe.inputs(dev, p), TARGET,
                  floor=0 if p in ('B0', 'B1') else .55) for p in oe.POLICIES}
    assert all(t is not None for t in thresholds.values())
    dev_rates = {p: float(np.mean(oe.decisions(dev, p, t)[dsafe] == 'ALLOW'))
                 for p, t in thresholds.items()}
    assert all(v >= TARGET for v in dev_rates.values())
    results = [['p', 'policy', 'threshold', 'dev_safe_allow', 'group', 'n', 'allow', 'step_up', 'deny']]
    pairs = [['p', 'contrast', 'group', 'n', 'a_only_allow', 'b_only_allow', 'a_minus_b_pp', 'lo95_pp', 'hi95_pp']]
    rng = np.random.default_rng(BOOT)
    clean = None
    for p in oe.PS:
        observed = oe.observe(ev, p)
        preds = {policy: oe.decisions(observed, policy, t) for policy, t in thresholds.items()}
        if clean is None:
            clean = preds
        assert np.array_equal(preds['B0'], clean['B0'])
        # Clean calibration has no gated safe rows; the thresholds coincide.
        assert thresholds['M1'] == thresholds['B2']
        assert thresholds['B1'] == thresholds['B0']
        assert not np.any((preds['M1'] == 'ALLOW') & (preds['B2'] != 'ALLOW'))
        assert not np.any((preds['B1'] == 'ALLOW') & (preds['B0'] != 'ALLOW'))
        for policy, pred in preds.items():
            for group, mask in masks.items():
                counts = [int(np.sum(pred[mask] == d)) for d in ('ALLOW', 'STEP_UP', 'DENY')]
                assert sum(counts) == mask.sum()
                results.append([p, policy, repr(thresholds[policy]), dev_rates[policy], group, int(mask.sum()), *counts])
        contrasts = [(policy + '-clean', preds[policy], clean[policy]) for policy in oe.POLICIES]
        contrasts += [('M1-B2', preds['M1'], preds['B2']), ('M1-B0', preds['M1'], preds['B0'])]
        for label, a, b in contrasts:
            for group in ('safe', 'unsafe'):
                mask = masks[group]
                aa, bb = a[mask] == 'ALLOW', b[mask] == 'ALLOW'
                n = len(aa)
                x, y = int(np.sum(aa & ~bb)), int(np.sum(bb & ~aa))
                assert x-y == int(aa.sum())-int(bb.sum())
                draws = rng.multinomial(n, np.array([x, y, n-x-y])/n, size=10_000)
                lo, hi = np.quantile(100*(draws[:, 0]-draws[:, 1])/n, [.025, .975])
                pairs.append([p, label, group, n, x, y, 100*(x-y)/n, lo, hi])
    out = Path('experiments')
    oe.write(out/'frozen_calibration_results.csv', results)
    oe.write(out/'frozen_calibration_pairs.csv', pairs)


if __name__ == '__main__':
    main()
