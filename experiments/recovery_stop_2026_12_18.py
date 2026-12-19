"""Synthetic cost-aware acquisition: first-failure stopping sensitivity."""
import csv
from pathlib import Path
import numpy as np
from scipy.special import logit
from experiments import acquisition_cost_2026_12_17 as ac

ab = ac.ab
COST = ac.COST
BASE = Path('experiments/recovery_stop_2026_12_18')


def acquire(x, mask, w, b, t, tie, success, cap, stop):
    obs = np.where(mask, np.nan, x)
    req = np.zeros_like(mask, dtype=bool)
    got = req.copy()
    a = abs(w)
    denom = np.where(a > 0, a, 1.)
    remaining = cap
    while remaining >= COST.min():
        lo, hi = ab.bounds(obs, w, b)
        valid = (np.isnan(obs) & ~req & (a > 0) & (COST <= remaining)
                 & (ab.decision(lo, hi, t) == 0)[:, None])
        if stop:
            valid &= ~(req & ~got).any(1)[:, None]
        primary = (np.clip((lo[:, None]+a-t)/denom, 0, 1)
                   + np.clip((t-hi[:, None]+a)/denom, 0, 1))/COST
        primary = np.where(valid, primary, -np.inf)
        secondary = np.broadcast_to(a/COST, valid.shape)
        cols = np.lexsort((tie, secondary, primary), axis=1)[:, -1]
        rows = np.flatnonzero(valid.any(1))
        if not len(rows):
            break
        c = cols[rows]
        order = np.lexsort((tie[rows,c], secondary[rows,c], primary[rows,c]))[::-1]
        r, c = rows[order], c[order]
        k = np.searchsorted(np.cumsum(COST[c]), remaining, side='right')
        assert k > 0
        r, c = r[:k], c[:k]
        remaining -= int(COST[c].sum())
        assert not req[r,c].any()
        req[r,c] = True
        ok = success[r,c]
        got[r[ok],c[ok]] = True
        obs[r[ok],c[ok]] = x[r[ok],c[ok]]
    final = ab.decision(*ab.bounds(obs, w, b), t)
    full = ab.decision(*ab.bounds(x, w, b), t)
    assert np.array_equal(final[final != 0], full[final != 0])
    assert not (req & ~mask).any() and not (got & ~req).any()
    assert int((req*COST).sum()) == cap-remaining >= 0
    return final, req, got


def selftest():
    rng = np.random.default_rng(1218)
    x = rng.random((25,8)); mask = rng.random(x.shape) < .5
    tie, u = rng.random(x.shape), rng.random(x.shape)
    for w in (np.ones(8)/8, rng.normal(size=8)):
        for cap in (0, 17, 500):
            for p in (0., .5, 1.):
                old = ac.acquire(x,mask,w,.1,.4,tie,u<p,COST,cap,True)
                new = acquire(x,mask,w,.1,.4,tie,u<p,cap,False)
                assert all(np.array_equal(a,b) for a,b in zip(old,new))
                d, req, got = acquire(x,mask,w,.1,.4,tie,u<p,cap,True)
                if p == 0:
                    assert (req.sum(1) <= 1).all()
                    z = np.where(mask,1-x,x)
                    assert np.array_equal(req,acquire(z,mask,w,.1,.4,tie,u<p,cap,True)[1])
                if p == 1 and cap == 500:
                    assert not (d == 0).any()


def main():
    selftest()
    rows = [['rep','condition','policy','rho','stop','group','n',
             'allow','deny','unresolved','requests','recovered','touched','spent','cap']]
    old = np.random.SeedSequence(2026121201).spawn(ab.REPS)
    for rep, seed in enumerate(np.random.SeedSequence(ab.ROOT).spawn(ab.REPS)):
        train, cal, _ = old[rep].spawn(3)
        ev, ms, ts, us = seed.spawn(4)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names) = [ab.ro.sample(s,1.) for s in (train,cal,ev)]
        tx,cx,x = map(ab.cw.orient,(tx,cx,x))
        theta,_,_ = ab.cw.fit(tx,ty,False)
        w,_,_ = ab.gw.fit(tx,ty,.03,0.)
        masks = {'mcar_0.3':np.random.default_rng(ms).random(x.shape)<.3,
                 'retained_outage':np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)}
        tie,u = np.random.default_rng(ts).random(x.shape),np.random.default_rng(us).random(x.shape)
        mix = np.random.default_rng(2026121800+rep).random((len(x),1))
        groups = {'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,
                  **{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for policy,(w,b) in {'F0.03':(w,None),'LR':(theta[1:],theta[0])}.items():
            cs = ab.fs.score(cx,w,b)
            threshold = ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
            assert threshold is not None and (cs[cy]>=threshold).mean()>=ab.ro.TARGET
            t,bb = (threshold,0.) if b is None else (logit(threshold),b)
            for condition,mask in masks.items():
                for rho in (0., .5, 1.):
                    success = np.where(mix<rho,u[:,:1],u)<.5
                    for stop in (False, True):
                        cap = 2*len(x)
                        d,req,got = acquire(x,mask,w,bb,t,tie,success,cap,stop)
                        if stop and rho == 1:
                            assert (req[~success[:,0]].sum(1)<=1).all()
                        for g,m in groups.items():
                            n = int(m.sum()); counts = [int((m&(d==v)).sum()) for v in (1,-1,0)]
                            assert n>0 and sum(counts)==n
                            rows.append([rep,condition,policy,rho,int(stop),g,n,*counts,
                                         int(req[m].sum()),int(got[m].sum()),int(req[m].any(1).sum()),
                                         int((req[m]*COST).sum()),cap])
    with Path(str(BASE)+'_results.csv').open('w',newline='') as f:
        csv.writer(f).writerows(rows)


if __name__ == '__main__':
    main()
