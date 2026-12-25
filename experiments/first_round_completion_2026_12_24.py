"""Paired synthetic first-round allocation: forecasts rank requests, never grant access."""
import csv
import sys
import numpy as np
from experiments import completion_validation_2026_12_23 as cv
from experiments import continuous_lookahead_2026_12_22 as base

ab, COST = base.ab, base.COST
ROOT, REPS = 2026122401, 5


def candidates(train, obs, w, t, seed):
    """Rank one eligible feature per endpoint and estimator using visible evidence only."""
    best = np.full((len(obs), 3, 3), -np.inf)
    patterns, inv = np.unique(np.isnan(obs), axis=0, return_inverse=True)
    for i in range(len(patterns)):
        ix = np.flatnonzero(inv == i)
        for action, rows, ps in cv.forecasts(train, obs[ix], w, t, seed):
            if len(action) != 1:
                continue
            j = action[0]
            for row, p in zip(ix[rows], ps):
                for mode, v in enumerate(p):
                    key = (.5*v/COST[j], abs(w[j])/COST[j], -j)
                    if key > tuple(best[row, mode]):
                        best[row, mode] = key
    return best


def allocate(best, mode, cap):
    """At most one attempt per endpoint; charge every request, successful or not."""
    keys = best[:, mode]
    rows = np.flatnonzero(np.isfinite(keys[:, 0]))
    order = sorted(rows, key=lambda i: (*keys[i], -i), reverse=True)
    req = []
    left = cap
    for i in order:
        j = int(-keys[i, 2])
        if COST[j] <= left:
            req.append((i, j)); left -= int(COST[j])
    return np.asarray(req, dtype=int).reshape(-1, 2)


def replay(x, obs, w, t, success, req, cap):
    rows, cols = req.T
    assert len(np.unique(rows)) == len(rows) and np.isnan(obs[rows, cols]).all()
    assert COST[cols].sum() <= cap
    z = obs.copy(); ok = success[rows, cols]
    z[rows[ok], cols[ok]] = x[rows[ok], cols[ok]]
    initial = ab.decision(*ab.bounds(obs,w,0),t)
    d = ab.decision(*ab.bounds(z,w,0),t)
    full = ab.decision(*ab.bounds(x,w,0),t)
    assert np.array_equal(d[d!=0],full[d!=0]) and np.array_equal(d[initial!=0],initial[initial!=0])
    spent = np.zeros(len(x),int); spent[rows] = COST[cols]
    recovered = np.zeros(len(x),bool); recovered[rows[ok]] = True
    return d, spent, recovered


def selftest():
    rng = np.random.default_rng(24)
    train = rng.random((200,8)); x = rng.random((30,8)); w = rng.normal(size=8)
    mask = rng.random(x.shape)<.4; obs = np.where(mask,np.nan,x)
    best = candidates(train,obs,w,.3,np.random.default_rng(1))
    changed = candidates(train,np.where(mask,np.nan,np.where(mask,1-x,x)),w,.3,np.random.default_rng(1))
    assert np.array_equal(best,changed)
    for mode in range(3):
        assert not len(allocate(best,mode,0))
        req = allocate(best,mode,30)
        a = replay(x,obs,w,.3,np.zeros_like(mask),req,30)
        b = replay(np.where(mask,1-x,x),obs,w,.3,np.zeros_like(mask),req,30)
        assert all(np.array_equal(v,z) for v,z in zip(a,b))


def main():
    selftest(); out = csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(['rep','condition','mode','group','n','allow','deny','unresolved','spent','requests','recovered','untouched_unresolved'])
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(REPS)):
        tr,ca,ev,ms,us,ds = seed.spawn(6)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names) = [ab.ro.sample(s,1.) for s in (tr,ca,ev)]
        tx,cx,x = map(ab.cw.orient,(tx,cx,x)); w,_,_ = ab.gw.fit(tx,ty,.03,0.)
        cs = ab.fs.score(cx,w,None); t = ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
        assert t is not None and (cs[cy]>=t).mean()>=ab.ro.TARGET
        masks = {'mcar':np.random.default_rng(ms).random(x.shape)<.3,
                 'outage':np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)}
        success = np.random.default_rng(us).random(x.shape)<.5
        groups = {'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,
                  **{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for (condition,mask), donor in zip(masks.items(),ds.spawn(2)):
            obs = np.where(mask,np.nan,x); best = candidates(tx,obs,w,t,np.random.default_rng(donor))
            for mode,label in enumerate(cv.MODES):
                req = allocate(best,mode,len(x)); d,spent,recovered = replay(x,obs,w,t,success,req,len(x))
                for name,m in groups.items():
                    out.writerow([rep,condition,label,name,int(m.sum()),int((m&(d==1)).sum()),int((m&(d==-1)).sum()),int((m&(d==0)).sum()),int(spent[m].sum()),int((spent[m]>0).sum()),int(recovered[m].sum()),int((m&(d==0)&(spent==0)).sum())])


if __name__=='__main__': main()
