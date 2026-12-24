"""Held-out synthetic validation of evidence-completion probabilities, not access policies."""
import csv
import itertools
import sys
import numpy as np
from scipy.spatial import cKDTree
from experiments.continuous_lookahead_2026_12_22 import ab, resolved

ROOT, REPS, K = 2026122301, 10, 81
MODES = ('marginal', 'joint', 'conditional')


def donors(train, observed, rng):
    """Select joint donor rows using only available features, never hidden values."""
    known = ~np.isnan(observed[0])
    assert np.all(~np.isnan(observed) == known)
    fixed = rng.choice(len(train), K, replace=False)
    if not known.any():
        return np.broadcast_to(fixed, (len(observed), K)), fixed
    scale = np.maximum(train[:, known].std(0), 1e-8)
    tree = cKDTree(train[:, known]/scale)
    _, idx = tree.query(observed[:, known]/scale, k=K, workers=1)
    return idx, fixed


def forecasts(train, obs, w, t, rng):
    """Yield action, selected row indexes and probability forecasts for one mask."""
    lo, hi = ab.bounds(obs, w, 0)
    rows = np.flatnonzero(~resolved(lo, hi, t))
    if not len(rows):
        return
    missing = np.flatnonzero(np.isnan(obs[0]) & (w != 0))
    idx, fixed = donors(train, obs[rows], rng)
    a = abs(w)
    contrib = train*w-np.minimum(w, 0)
    nodes = np.quantile(contrib, (np.arange(9)+.5)/9, axis=0).T
    for size in (1, 2):
        for action in itertools.combinations(missing, size):
            cols = list(action)
            width = a[cols].sum()
            marginal = np.array(list(itertools.product(*(nodes[j] for j in cols)))).sum(1)
            joint = contrib[fixed][:, cols].sum(1)
            conditional = contrib[idx][:, :, cols].sum(2)
            ps = [resolved(lo[rows,None]+z, hi[rows,None]-width+z, t).mean(1)
                  for z in (marginal, joint, conditional)]
            yield action, rows, np.stack(ps, axis=1)


def evaluate(train, x, mask, w, t, rng):
    obs = np.where(mask, np.nan, x)
    totals = {s: np.zeros((3, 4)) for s in (1, 2)}
    patterns, inv = np.unique(mask, axis=0, return_inverse=True)
    for i, pattern in enumerate(patterns):
        ix = np.flatnonzero(inv == i)
        for action, rows, ps in forecasts(train, obs[ix], w, t, rng):
            rr = ix[rows]
            revealed = obs[rr].copy()
            revealed[:, list(action)] = x[rr][:, list(action)]
            d = ab.decision(*ab.bounds(revealed, w, 0), t)
            full = ab.decision(*ab.bounds(x[rr], w, 0), t)
            assert np.array_equal(d[d!=0], full[d!=0])
            y = (d != 0)[:, None]
            assert np.all((ps >= 0) & (ps <= 1))
            totals[len(action)] += np.column_stack((np.full(3, len(rr)),
                np.full(3, y.sum()), ps.sum(0), ((ps-y)**2).sum(0)))
    return totals


def selftest():
    rng = np.random.default_rng(123)
    train = rng.random((200, 8)); x = rng.random((12, 8))
    mask = np.zeros_like(x, bool); mask[:, :3] = True
    w = np.array([.4, -.3, .3, 0, 0, 0, 0, 0])
    obs = np.where(mask, np.nan, x)
    p = list(forecasts(train, obs, w, .2, np.random.default_rng(1)))
    z = np.where(mask, 1-x, x)
    p2 = list(forecasts(train, np.where(mask, np.nan, z), w, .2, np.random.default_rng(1)))
    assert len(p) == len(p2) == 6
    for a, b in zip(p, p2):
        assert a[0] == b[0] and np.array_equal(a[1], b[1]) and np.array_equal(a[2], b[2])
    # All missing evidence restored: resolution probability must be exactly one.
    mask[:, 2] = False
    for action, _, ps in forecasts(train, np.where(mask, np.nan, x), w, .2, np.random.default_rng(2)):
        if len(action) == 2:
            assert np.all(ps == 1)


def main():
    selftest()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['rep','condition','size','mode','n','events','predicted','brier'])
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(REPS)):
        tr, ca, ev, ms, ds = seed.spawn(5)
        (_,tx,ty,_), (_,cx,cy,_), (_,x,_,_) = [ab.ro.sample(s, 1.) for s in (tr,ca,ev)]
        tx,cx,x = map(ab.cw.orient, (tx,cx,x))
        w,_,_ = ab.gw.fit(tx,ty,.03,0.)
        cs = ab.fs.score(cx,w,None)
        t = ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
        assert t is not None and (cs[cy]>=t).mean()>=ab.ro.TARGET
        masks = {'mcar': np.random.default_rng(ms).random(x.shape)<.3,
                 'outage': np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)}
        for (condition, mask), donor_seed in zip(masks.items(), ds.spawn(2)):
            for size, table in evaluate(tx,x,mask,w,t,np.random.default_rng(donor_seed)).items():
                assert np.all(table[:,0] == table[0,0]) and np.all(table[:,1] == table[0,1])
                for mode,(n,events,pred,brier) in zip(MODES,table):
                    assert n > 0
                    out.writerow([rep,condition,size,mode,int(n),int(events),pred/n,brier/n])


if __name__ == '__main__':
    main()
