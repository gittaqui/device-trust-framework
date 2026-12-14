"""Research-only: frozen-score decisions with bounded missing evidence."""
import csv
from itertools import product
from pathlib import Path
import numpy as np
from experiments import repeated_overlap as ro, constrained_weights as cw
from experiments import governance_weights as gw, frozen_signal_shift as fs

ROOT = 2026121301
CAL = Path('experiments/label_blind_shift_2026_12_12_calibration.csv')
OUT = Path('experiments/missing_interval_2026_12_13_results.csv')


def decisions(x, missing, w, b, t):
    # Each missing coordinate is only known to lie in [0,1].
    low = fs.score(np.where(missing, (w < 0).astype(float), x), w, b)
    high = fs.score(np.where(missing, (w >= 0).astype(float), x), w, b)
    mid = fs.score(np.where(missing, .5, x), w, b)
    full = fs.score(x, w, b) >= t
    interval = np.where(low >= t, 1, np.where(high < t, -1, 0))
    assert np.all(low <= high + 1e-12)
    assert not np.any((interval == 1) & ~full)
    assert not np.any((interval == -1) & full)
    return interval, np.where(mid >= t, 1, -1), full


def selftest():
    rng = np.random.default_rng(17)
    for w, b in [(np.ones(8)/8, None), (rng.normal(size=8), .2)]:
        x = rng.random((1, 8))
        for m in product((False, True), repeat=8):
            mask = np.array([m])
            corners = np.array(list(product((0., 1.), repeat=sum(m))))
            xx = np.repeat(x, len(corners), axis=0)
            xx[:, mask[0]] = corners
            s = fs.score(xx, w, b)
            for t in (.25, .5, .75):
                d, _, _ = decisions(x, mask, w, b, t)
                expected = 1 if np.all(s >= t) else -1 if np.all(s < t) else 0
                assert d.item() == expected


def main():
    selftest()
    models = list(csv.DictReader(CAL.open()))
    assert len(models) == 210
    header = ['rep','condition','policy','method','group','n','allow','step_up','deny','step_up_full_allow','full_allow']
    rows = []
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(30)):
        ev, ms = seed.spawn(2)
        _, raw, y, names = ro.sample(ev, 1.)
        x = cw.orient(raw)
        u = np.random.default_rng(ms).random(x.shape)
        masks = {f'mcar_{p:.1f}': u < p for p in (0., .1, .3, .5)}
        for name, cols in [('retained_outage', fs.RETAINED), ('discarded_outage', fs.DISCARDED)]:
            masks[name] = np.zeros_like(x, dtype=bool)
            masks[name][:, list(cols)] = True
        groups = {'safe': y, 'unsafe': ~y, **{s[0]: names == s[0] for s in ro.ob.SCENARIOS}}
        for r in (r for r in models if int(r['rep']) == rep):
            w = np.array([float(r[k]) for k in gw.NAMES])
            b = float(r['intercept']) if r['intercept'] else None
            t = float(r['threshold'])
            for condition, missing in masks.items():
                interval, midpoint, full = decisions(x, missing, w, b, t)
                if condition == 'mcar_0.0':
                    assert np.array_equal(interval, midpoint)
                for method, d in [('interval', interval), ('midpoint', midpoint)]:
                    for group, g in groups.items():
                        counts = [int(np.sum(g & (d == k))) for k in (1, 0, -1)]
                        n = int(g.sum())
                        assert n > 0 and sum(counts) == n
                        rows.append([rep, condition, r['policy'], method, group, n, *counts,
                                     int(np.sum(g & (d == 0) & full)), int(np.sum(g & full))])
    assert len(rows) == 30*6*7*2*9
    with OUT.open('w', newline='') as f:
        csv.writer(f).writerows([header, *rows])


if __name__ == '__main__':
    main()
