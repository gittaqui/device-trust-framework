"""Synthetic adaptive acquisition at matched feature-unit budgets; research only."""
import csv
from pathlib import Path
import numpy as np
from scipy.special import logit
from experiments import repeated_overlap as ro, constrained_weights as cw
from experiments import governance_weights as gw, frozen_signal_shift as fs
from experiments import observation_error as oe, missing_interval_2026_12_13 as mi

ROOT = 2026121501
REPS = 30
RULES = ('random', 'margin', 'width', 'resolution')
BUDGETS = (.5, 1.)
RECOVERY = (.5, 1.)
OUT = Path('experiments/acquisition_budget_2026_12_15_results.csv')


def bounds(observed, w, b):
    missing = np.isnan(observed)
    low = np.where(missing, np.minimum(w, 0), observed*w).sum(1)+b
    high = np.where(missing, np.maximum(w, 0), observed*w).sum(1)+b
    return low, high


def decision(low, high, t):
    return np.where(low >= t, 1, np.where(high < t, -1, 0))


def choose(observed, attempted, w, b, t, tie, rule, remaining):
    """At most one request per unresolved row in a round; no hidden inputs."""
    low, high = bounds(observed, w, b)
    a = np.abs(w)
    valid = np.isnan(observed) & ~attempted & (a > 0) & (decision(low, high, t) == 0)[:, None]
    width = np.broadcast_to(a, valid.shape)
    if rule == 'random':
        primary, secondary = tie, np.zeros_like(tie)
    elif rule == 'margin':
        primary = np.broadcast_to(-abs((low+high)/2-t)[:, None], valid.shape)
        secondary = np.zeros_like(tie)
    elif rule == 'width':
        primary, secondary = width, np.zeros_like(tie)
    elif rule == 'resolution':
        # Uniform missing-coordinate heuristic, not an estimated posterior.
        denom = np.where(a > 0, a, 1.)
        primary = (np.clip((low[:, None]+a-t)/denom, 0, 1)
                   + np.clip((t-high[:, None]+a)/denom, 0, 1))
        secondary = width
    else:
        raise ValueError(rule)
    primary = np.where(valid, primary, -np.inf)
    cols = np.lexsort((tie, secondary, primary), axis=1)[:, -1]
    rows = np.flatnonzero(valid.any(1))
    c = cols[rows]
    order = np.lexsort((tie[rows,c], secondary[rows,c], primary[rows,c]))[::-1]
    rows = rows[order[:remaining]]
    return rows, cols[rows]


def acquire(x, mask, w, b, t, tie, uniforms, rule, cap, p):
    observed = np.where(mask, np.nan, x)
    attempted = np.zeros_like(mask)
    got = np.zeros_like(mask)
    initial = decision(*bounds(observed,w,b),t)
    while attempted.sum() < cap:
        rows, cols = choose(observed, attempted, w,b,t,tie,rule,cap-int(attempted.sum()))
        if not len(rows):
            break
        assert not attempted[rows,cols].any() and np.isnan(observed[rows,cols]).all()
        attempted[rows,cols] = True
        success = uniforms[rows,cols] < p
        r,c = rows[success],cols[success]
        got[r,c] = True
        observed[r,c] = x[r,c]
    final = decision(*bounds(observed,w,b),t)
    full = decision(*bounds(x,w,b),t)
    assert np.array_equal(final[initial != 0],initial[initial != 0])
    assert np.array_equal(final[final != 0],full[final != 0])
    assert attempted.sum() <= cap and not (attempted & ~mask).any()
    assert np.array_equal(np.isnan(observed),mask & ~got)
    if p == 0 or cap == 0:
        assert np.array_equal(initial,final)
    return initial,final,attempted,got


def selftest():
    rng = np.random.default_rng(1215)
    x = rng.random((100,8)); mask = rng.random(x.shape) < .4
    tie,u = rng.random(x.shape),rng.random(x.shape)
    for w in (np.ones(8)/8,rng.normal(size=8)):
        b,t = .1,.4
        for rule in RULES:
            for p,cap in ((0,17),(1,0),(1,800),(.5,17)):
                init,d,req,got = acquire(x,mask,w,b,t,tie,u,rule,cap,p)
                if cap == 800 and p == 1:
                    assert not (d == 0).any()
                if p == 0:
                    assert not got.any()
                if p == 1:
                    assert np.array_equal(req,got)
            # With no recovery, selection cannot depend on unobserved values.
            a = acquire(x,mask,w,b,t,tie,u,rule,17,0)[2]
            z = np.where(mask,1-x,x)
            assert np.array_equal(a,acquire(z,mask,w,b,t,tie,u,rule,17,0)[2])
    # Known interval: resolving a .8-weight missing signal dominates .2.
    obs = np.array([[np.nan,np.nan]])
    for rule in ('width','resolution'):
        r,c = choose(obs,np.zeros_like(obs,bool),np.array([.8,.2]),0,.5,
                     np.array([[.1,.9]]),rule,1)
        assert r.tolist() == [0] and c.tolist() == [0]


def main():
    selftest()
    rows = [['rep','condition','policy','rule','budget_per_endpoint','recovery','group','n',
             'initial_allow','initial_unresolved','allow','deny','unresolved','requests','recovered','touched','cap']]
    cal = [['rep','policy','threshold','intercept','safe_allow',*gw.NAMES]]
    old = np.random.SeedSequence(2026121201).spawn(REPS)
    for rep,seed in enumerate(np.random.SeedSequence(ROOT).spawn(REPS)):
        train,calibration,_ = old[rep].spawn(3)
        ev,ms,ts,us = seed.spawn(4)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names) = [ro.sample(s,1.) for s in (train,calibration,ev)]
        tx,cx,x = map(cw.orient,(tx,cx,x))
        theta,_,_ = cw.fit(tx,ty,False)
        w,_,_ = gw.fit(tx,ty,.03,0.)
        models = {'F0.03':(w,None),'LR':(theta[1:],theta[0])}
        mask = np.random.default_rng(ms).random(x.shape) < .3
        masks = {'mcar_0.3':mask,'retained_outage':np.broadcast_to(np.isin(np.arange(8),fs.RETAINED),x.shape)}
        tie,u = np.random.default_rng(ts).random(x.shape),np.random.default_rng(us).random(x.shape)
        groups = {'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,**{s[0]:names==s[0] for s in ro.ob.SCENARIOS}}
        for policy,(w,b) in models.items():
            cs = fs.score(cx,w,b)
            threshold = oe.select_threshold(zip(cs,cy,[True]*len(cy)),ro.TARGET)
            assert threshold is not None and 0 < threshold < 1 and (cs[cy]>=threshold).mean()>=ro.TARGET
            cal.append([rep,policy,threshold,'' if b is None else b,(cs[cy]>=threshold).mean(),*w])
            t,bb = (threshold,0.) if b is None else (logit(threshold),b)
            for condition,mask in masks.items():
                ref = mi.decisions(x,mask,w,b,threshold)[0]
                for budget in BUDGETS:
                    cap = int(budget*len(y))
                    for p in RECOVERY:
                        for rule in RULES:
                            init,d,req,got = acquire(x,mask,w,bb,t,tie,u,rule,cap,p)
                            assert np.array_equal(init,ref)
                            for g,m in groups.items():
                                n = int(m.sum()); counts = [int((m&(d==v)).sum()) for v in (1,-1,0)]
                                assert n>0 and sum(counts)==n
                                rows.append([rep,condition,policy,rule,budget,p,g,n,int((m&(init==1)).sum()),
                                             int((m&(init==0)).sum()),*counts,int(req[m].sum()),int(got[m].sum()),
                                             int(req[m].any(1).sum()),cap])
    assert len(rows)==1+REPS*2*2*len(BUDGETS)*len(RECOVERY)*len(RULES)*10
    for path,data in [(OUT,rows),(OUT.with_name(OUT.stem.replace('_results','_calibration')+'.csv'),cal)]:
        with path.open('w',newline='') as f:
            csv.writer(f).writerows(data)


if __name__ == '__main__':
    main()
