"""Paired synthetic cost/recovery sensitivity; not a live access policy."""
import csv
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import logit
from experiments import acquisition_budget_2026_12_15 as ab

BASE = Path('experiments/acquisition_cost_2026_12_17')
COST = np.array([1, 2, 3, 1, 2, 1, 4, 3])


def acquire(x, mask, w, b, t, tie, success, cost, cap, aware):
    obs = np.where(mask, np.nan, x)
    req = np.zeros_like(mask, dtype=bool)
    got = req.copy()
    initial = ab.decision(*ab.bounds(obs, w, b), t)
    a = abs(w)
    denom = np.where(a > 0, a, 1.)
    divisor = cost if aware else np.ones_like(cost)
    remaining = cap
    while remaining >= cost.min():
        lo, hi = ab.bounds(obs, w, b)
        valid = (np.isnan(obs) & ~req & (a > 0) & (cost <= remaining)
                 & (ab.decision(lo, hi, t) == 0)[:, None])
        primary = (np.clip((lo[:, None]+a-t)/denom, 0, 1)
                   + np.clip((t-hi[:, None]+a)/denom, 0, 1))/divisor
        primary = np.where(valid, primary, -np.inf)
        secondary = np.broadcast_to(a/divisor, valid.shape)
        cols = np.lexsort((tie, secondary, primary), axis=1)[:, -1]
        rows = np.flatnonzero(valid.any(1))
        c = cols[rows]
        order = np.lexsort((tie[rows,c], secondary[rows,c], primary[rows,c]))[::-1]
        r, c = rows[order], c[order]
        if not len(r):
            break
        # Execute the affordable ranked prefix, then recompute eligibility.
        k = np.searchsorted(np.cumsum(cost[c]), remaining, side='right')
        assert k > 0
        r, c = r[:k], c[:k]
        assert not req[r,c].any() and np.isnan(obs[r,c]).all()
        remaining -= int(cost[c].sum())
        req[r,c] = True
        ok = success[r,c]
        got[r[ok],c[ok]] = True
        obs[r[ok],c[ok]] = x[r[ok],c[ok]]
    final = ab.decision(*ab.bounds(obs, w, b), t)
    full = ab.decision(*ab.bounds(x, w, b), t)
    assert np.array_equal(final[initial != 0], initial[initial != 0])
    assert np.array_equal(final[final != 0], full[final != 0])
    assert not (req & ~mask).any() and not (got & ~req).any()
    assert int((req*cost).sum()) == cap-remaining >= 0
    return final, req, got


def selftest():
    rng = np.random.default_rng(1217)
    x = rng.random((70,8)); mask = rng.random(x.shape) < .4
    tie, u = rng.random(x.shape), rng.random(x.shape)
    for w in (np.ones(8)/8, rng.normal(size=8)):
        for cap in (0, 17, 70, 500):
            for p in (0., .5, 1.):
                old = ab.acquire(x,mask,w,.1,.4,tie,u,'resolution',cap,p)[1:]
                for aware in (False, True):
                    new = acquire(x,mask,w,.1,.4,tie,u<p,np.ones(8,int),cap,aware)
                    assert all(np.array_equal(a,b) for a,b in zip(old,new))
                    d, req, got = acquire(x,mask,w,.1,.4,tie,u<p,COST,cap,aware)
                    assert (req*COST).sum() <= cap
                    if p == 0:
                        z = np.where(mask,1-x,x)
                        other = acquire(z,mask,w,.1,.4,tie,u<p,COST,cap,aware)
                        assert np.array_equal(req,other[1]) and not got.any()
    # Perfect recovery with ample funds resolves every interval.
    assert not (acquire(x,mask,w,.1,.4,tie,u<1,COST,10000,True)[0]==0).any()


def main():
    selftest()
    rows = [['rep','condition','policy','cost_model','recovery','rule','group','n',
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
        groups = {'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,
                  **{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for policy,(w,b) in {'F0.03':(w,None),'LR':(theta[1:],theta[0])}.items():
            cs = ab.fs.score(cx,w,b)
            threshold = ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
            assert threshold is not None and (cs[cy]>=threshold).mean()>=ab.ro.TARGET
            t,bb = (threshold,0.) if b is None else (logit(threshold),b)
            for condition,mask in masks.items():
                for cost_model,cost,mult in [('unit',np.ones(8,int),1),('hetero',COST,2)]:
                    for recovery,success in [('independent',u<.5),('common',np.broadcast_to(u[:,:1]<.5,x.shape))]:
                        for rule in ('blind','aware'):
                            cap = mult*len(x)
                            d,req,got = acquire(x,mask,w,bb,t,tie,success,cost,cap,rule=='aware')
                            assert (req*cost).sum()<=cap
                            for g,m in groups.items():
                                n = int(m.sum()); counts = [int((m&(d==v)).sum()) for v in (1,-1,0)]
                                assert n>0 and sum(counts)==n
                                rows.append([rep,condition,policy,cost_model,recovery,rule,g,n,*counts,
                                             int(req[m].sum()),int(got[m].sum()),int(req[m].any(1).sum()),
                                             int((req[m]*cost).sum()),cap])
    with Path(str(BASE)+'_results.csv').open('w',newline='') as f:
        csv.writer(f).writerows(rows)
    d = pd.read_csv(str(BASE)+'_results.csv')
    keys = ['rep','condition','policy','cost_model','recovery','group']
    assert len(d)==ab.REPS*2*2*2*2*2*10 and not d.duplicated(keys+['rule']).any()
    for m in ('allow','unresolved','requests','recovered','touched','spent'):
        d[m+'_rate'] = 100*d[m]/d.n
    vals = [m+'_rate' for m in ('allow','unresolved','requests','recovered','touched','spent')]
    d.groupby(keys[1:]+['rule'])[vals].mean().to_csv(str(BASE)+'_summary.csv')
    pivot = d.pivot(index=keys,columns='rule',values=vals)
    delta = pd.DataFrame({m:pivot[(m,'aware')]-pivot[(m,'blind')] for m in vals})
    assert (delta.loc[delta.index.get_level_values('cost_model')=='unit']==0).all().all()
    z = delta.groupby(keys[1:]).agg(['mean','std','count'])
    z.columns = ['_'.join(c) for c in z.columns]
    for m in vals:
        assert (z[m+'_count']==ab.REPS).all()
        z[m+'_mcse'] = z[m+'_std']/np.sqrt(z[m+'_count'])
    z.to_csv(str(BASE)+'_contrasts.csv')


if __name__ == '__main__':
    main()
