"""Synthetic, matched-budget single-round evidence acquisition; research only."""
import csv
from pathlib import Path
import numpy as np
from experiments import repeated_overlap as ro, constrained_weights as cw
from experiments import governance_weights as gw, frozen_signal_shift as fs
from experiments import observation_error as oe
from experiments import missing_interval_2026_12_13 as mi

ROOT = 2026121401
CAP = .20
OUT = Path('experiments/step_up_2026_12_14_results.csv')
CALOUT = Path('experiments/step_up_2026_12_14_calibration.csv')


def encode(x, mask):
    return np.column_stack((np.where(mask, .5, x), mask.astype(float)))


def select(candidates, margin, k):
    # Stable tie breaking by original random sample order, never labels.
    ids = np.flatnonzero(candidates)
    assert 0 <= k <= len(ids)
    out = np.zeros(len(candidates), dtype=bool)
    out[ids[np.argsort(margin[ids], kind='stable')[:k]]] = True
    return out


def recover(mask, selected, uniforms, p):
    requested = mask & selected[:, None]
    recovered = requested & (uniforms < p)
    return mask & ~recovered, requested, recovered


def selftest():
    m = np.array([[True, True], [True, False], [False, False]])
    s = select(m.any(1), np.array([.1, .2, .0]), 1)
    assert s.tolist() == [True, False, False]
    u = np.array([[.2, .8], [.1, .1], [.1, .1]])
    for p, expected in [(0, 0), (.5, 1), (1, 2)]:
        left, req, got = recover(m, s, u, p)
        assert req.sum() == 2 and got.sum() == expected
        assert np.array_equal(left | got, m) and not np.any(left & got)
    assert np.array_equal(encode(np.ones_like(m, float), m),
                          encode(np.where(m, 0., 1.), m))


def main():
    selftest()
    frozen = list(csv.DictReader(mi.CAL.open()))
    rows, calrows = [], []
    for rep, (seed, old) in enumerate(zip(np.random.SeedSequence(ROOT).spawn(30),
                                          np.random.SeedSequence(2026121201).spawn(30), strict=True)):
        train, cal, _ = old.spawn(3)
        ev, trainmask, maskseed, recseed = seed.spawn(4)
        (_, tx, ty, _), (_, cx, cy, _), (_, ex, ey, names) = [ro.sample(s, 1.) for s in (train, cal, ev)]
        tx, cx, ex = map(cw.orient, (tx, cx, ex))
        rng = np.random.default_rng(trainmask)
        # Equal weighting of clean and three independent deletion masks.
        augmented = np.concatenate([encode(tx, np.zeros_like(tx, bool)),
                                    *[encode(tx, rng.random(tx.shape) < .3) for _ in range(3)]])
        theta, _, grad = cw.fit(augmented, np.tile(ty, 4), False)
        cs = fs.score(encode(cx, np.zeros_like(cx, bool)), theta[1:], theta[0])
        t = oe.select_threshold(zip(cs, cy, [True]*len(cy)), ro.TARGET)
        assert t is not None and (cs[cy] >= t).mean() >= ro.TARGET
        calrows.append([rep, t, float((cs[cy] >= t).mean()), grad, *theta])
        models = {}
        for r in frozen:
            if int(r['rep']) == rep and r['policy'] in ('F0.03', 'LR'):
                models[r['policy']] = (np.array([float(r[k]) for k in gw.NAMES]),
                    float(r['intercept']) if r['intercept'] else None, float(r['threshold']))
        assert len(models) == 2
        masks = {'mcar_0.3': np.random.default_rng(maskseed).random(ex.shape) < .3,
                 'retained_outage': np.broadcast_to(np.isin(np.arange(8), fs.RETAINED), ex.shape).copy()}
        uniforms = np.random.default_rng(recseed).random(ex.shape)
        groups = {'all': np.ones(len(ey), bool), 'safe': ey, 'unsafe': ~ey,
                  **{s[0]: names == s[0] for s in ro.ob.SCENARIOS}}
        for condition, mask in masks.items():
            initial, margins, candidates = {}, {}, {}
            for policy, (w,b,threshold) in models.items():
                initial[policy], _, _ = mi.decisions(ex, mask, w,b,threshold)
                margins[policy] = abs(fs.score(np.where(mask,.5,ex), w,b)-threshold)
                candidates[policy] = initial[policy] == 0
            ds = fs.score(encode(ex,mask), theta[1:],theta[0])
            initial['DEL_LR'] = np.where(ds >= t, 1, -1)
            margins['DEL_LR'] = abs(ds-t)
            candidates['DEL_LR'] = mask.any(1)
            k = min(int(CAP*len(ey)), *(int(c.sum()) for c in candidates.values()))
            for policy in initial:
                selected = select(candidates[policy], margins[policy], k)
                for p in (0., .5, 1.):
                    left, req, got = recover(mask,selected,uniforms,p)
                    if policy == 'DEL_LR':
                        d = np.where(fs.score(encode(ex,left),theta[1:],theta[0]) >= t,1,-1)
                    else:
                        d, _, _ = mi.decisions(ex,left,*models[policy])
                    assert np.array_equal(d[~selected],initial[policy][~selected])
                    if p == 0: assert np.array_equal(d,initial[policy])
                    nreq, ngot = req.sum(1), got.sum(1)
                    failed = selected & (ngot == 0)
                    partial = selected & (ngot > 0) & (ngot < nreq)
                    complete = selected & (ngot == nreq)
                    assert np.array_equal(failed | partial | complete, selected)
                    for g,m in groups.items():
                        counts = [int((m & (d == v)).sum()) for v in (1,-1,0)]
                        assert sum(counts) == m.sum()
                        rows.append([rep,condition,policy,p,g,int(m.sum()),*counts,
                                     int((m&selected).sum()),int(nreq[m].sum()),int(ngot[m].sum()),
                                     int((m&failed).sum()),int((m&partial).sum()),int((m&complete).sum())])
    assert len(rows) == 30*2*3*3*10
    with OUT.open('w',newline='') as f:
        csv.writer(f).writerows([['rep','condition','policy','recovery','group','n','allow','deny','unresolved',
                                 'attempted','requested_features','recovered_features','failed','partial','complete'],*rows])
    with CALOUT.open('w',newline='') as f:
        csv.writer(f).writerows([['rep','threshold','clean_cal_safe_allow','gradient_max','intercept',
                                 *gw.NAMES,*['missing_'+n for n in gw.NAMES]],*calrows])


if __name__ == '__main__':
    main()
