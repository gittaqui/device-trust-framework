"""Exploratory synthetic bounded-error comparison; run python -m experiments.learned_baseline."""
import random
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from experiments import observation_error as oe
from src.generate_synthetic_data import generate_row

N = 50_000
SEEDS = (20261210, 20261211, 20261212)
NOISE_SEED = 20261213
BOOT_SEED = 20261214
TARGET = .85
AMPLITUDES = (0., .05, .15, .30)
FEATURES = ('compliance', 'endpoint_health', 'identity_assurance', 'patch_posture',
            'security_coverage', 'freshness', 'threat_risk', 'anomaly_risk')
POLICIES = (*oe.POLICIES, 'LR')


def sample(seed):
    rng = random.Random(seed)
    rows = [generate_row(rng, i) for i in range(N)]
    x = np.array([[r[k] for k in FEATURES] for r in rows])
    y = np.array([bool(r['safe_for_ordinary_access']) for r in rows])
    scenarios = np.array([r['scenario'] for r in rows])
    return rows, x, y, scenarios


def observe(rows, x):
    out = []
    for latent, values in zip(rows, x, strict=True):
        row = dict(latent, **dict(zip(FEATURES, values, strict=True)))
        score = oe.raw_score(row)
        gate = oe.tm.calculate_trust(row).hard_gate is not None
        out.append((row, score, gate))
    return out


def main():
    _, train_x, train_y, _ = sample(SEEDS[0])
    cal_rows, cal_x, cal_y, _ = sample(SEEDS[1])
    ev_rows, ev_x, ev_y, scenarios = sample(SEEDS[2])
    model = LogisticRegression(C=1., solver='lbfgs', max_iter=1000, tol=1e-8)
    model.fit(train_x, train_y)
    assert tuple(model.classes_) == (False, True) and model.n_iter_[0] < 1000
    cal = observe(cal_rows, cal_x)
    lr_cal = model.predict_proba(cal_x)[:, 1]
    thresholds = {p: oe.select_threshold(oe.inputs(cal, p), TARGET,
                  floor=0 if p in ('B0', 'B1') else .55) for p in oe.POLICIES}
    thresholds['LR'] = oe.select_threshold(zip(lr_cal, cal_y, [True]*N), TARGET)
    assert all(t is not None for t in thresholds.values())
    dev_rates = {p: float(np.mean(oe.decisions(cal, p, thresholds[p])[cal_y] == 'ALLOW'))
                 for p in oe.POLICIES}
    dev_rates['LR'] = float(np.mean(lr_cal[cal_y] >= thresholds['LR']))
    assert all(v >= TARGET for v in dev_rates.values())
    noise = np.random.default_rng(NOISE_SEED).uniform(-1, 1, ev_x.shape)
    rng = np.random.default_rng(BOOT_SEED)
    masks = {'safe': ev_y, 'unsafe': ~ev_y,
             **{s: scenarios == s for s in sorted(set(scenarios))}}
    results = [['amplitude', 'policy', 'threshold', 'cal_safe_allow', 'group', 'n', 'allow', 'not_allow']]
    pairs = [['amplitude', 'contrast', 'group', 'n', 'a_only_allow', 'b_only_allow',
              'a_minus_b_pp', 'lo95_pp', 'hi95_pp']]
    for amplitude in AMPLITUDES:
        x = np.clip(ev_x + amplitude*noise, 0, 1)
        assert np.max(np.abs(x-ev_x)) <= amplitude+1e-12
        if amplitude == 0:
            assert np.array_equal(x, ev_x)
        observed = observe(ev_rows, x)
        assert np.array_equal([r['safe_for_ordinary_access'] for r, _, _ in observed], ev_y)
        pred = {p: oe.decisions(observed, p, thresholds[p]) == 'ALLOW' for p in oe.POLICIES}
        pred['LR'] = model.predict_proba(x)[:, 1] >= thresholds['LR']
        assert thresholds['M1'] == thresholds['B2'] and thresholds['B1'] == thresholds['B0']
        assert not np.any(pred['M1'] & ~pred['B2'])
        assert not np.any(pred['B1'] & ~pred['B0'])
        for p, a in pred.items():
            for group, mask in masks.items():
                n, k = int(mask.sum()), int(a[mask].sum())
                assert 0 <= k <= n
                results.append([amplitude, p, repr(float(thresholds[p])), dev_rates[p], group, n, k, n-k])
        for a, b in (('M1', 'LR'), ('B2', 'LR'), ('M1', 'B0'), ('M1', 'B2')):
            for group in ('safe', 'unsafe'):
                mask = masks[group]
                aa, bb = pred[a][mask], pred[b][mask]
                n = len(aa)
                u, v = int((aa & ~bb).sum()), int((bb & ~aa).sum())
                assert u-v == int(aa.sum())-int(bb.sum())
                draws = rng.multinomial(n, np.array([u, v, n-u-v])/n, size=10_000)
                lo, hi = np.quantile(100*(draws[:, 0]-draws[:, 1])/n, [.025, .975])
                pairs.append([amplitude, a+'-'+b, group, n, u, v, 100*(u-v)/n, lo, hi])
    out = Path('experiments')
    oe.write(out/'learned_baseline_results.csv', results)
    oe.write(out/'learned_baseline_pairs.csv', pairs)
    oe.write(out/'learned_baseline_coefficients.csv', [['feature', 'coefficient'],
             *zip(FEATURES, model.coef_[0]), ['intercept', model.intercept_[0]]])


if __name__ == '__main__':
    main()
