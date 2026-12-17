"""Synthetic matched-cap breadth versus concentrated evidence acquisition."""
import csv
from pathlib import Path
import numpy as np
from scipy.special import logit
from experiments import acquisition_budget_2026_12_15 as ab

BASE = Path('experiments/acquisition_depth_2026_12_16')


def depth(x, mask, w, b, t, tie, u, cap, p):
    # Independently simulate each endpoint's adaptive path, then consume a
    # prefix in the frozen initial priority order. No future path affects rank.
    obs = np.where(mask, np.nan, x)
    req = np.zeros_like(mask)
    steps = np.zeros_like(x, dtype=int)
    order, _ = ab.choose(obs, req, w, b, t, tie, 'resolution', len(x))
    initial = ab.decision(*ab.bounds(obs, w, b), t)
    for step in range(1, x.shape[1]+1):
        r,c = ab.choose(obs,req,w,b,t,tie,'resolution',len(x))
        if not len(r):
            break
        assert not req[r,c].any()
        req[r,c] = True
        steps[r,c] = step
        ok = u[r,c] < p
        obs[r[ok],c[ok]] = x[r[ok],c[ok]]
    counts = req[order].sum(1)
    starts = np.r_[0,np.cumsum(counts)[:-1]] if len(order) else np.array([],int)
    remaining = np.zeros(len(x),int)
    remaining[order] = np.maximum(0,cap-starts)
    req = (steps>0)&(steps<=remaining[:,None])
    got = req&(u<p)
    obs = np.where(mask&~got,np.nan,x)
    final = ab.decision(*ab.bounds(obs,w,b),t)
    full = ab.decision(*ab.bounds(x,w,b),t)
    assert req.sum()==min(cap,counts.sum()) and not (req&~mask).any()
    assert np.array_equal(final[initial!=0],initial[initial!=0])
    assert np.array_equal(final[final!=0],full[final!=0])
    return initial,final,req,got


def selftest():
    rng=np.random.default_rng(1216)
    x=rng.random((80,8)); mask=rng.random(x.shape)<.4
    tie,u=rng.random(x.shape),rng.random(x.shape)
    for w in (np.ones(8)/8,rng.normal(size=8)):
        for cap,p in ((0,1),(17,0),(17,.5),(640,1)):
            initial,final,req,got=depth(x,mask,w,.1,.4,tie,u,cap,p)
            if p==0 or cap==0:
                assert np.array_equal(initial,final) and not got.any()
            if cap==640:
                assert not (final==0).any()
            # Compare with an explicit sequential implementation on a small batch.
            obs=np.where(mask,np.nan,x); attempted=np.zeros_like(mask)
            order,cols=ab.choose(obs,attempted,w,.1,.4,tie,'resolution',len(x))
            spent=0
            for i,j in zip(order,cols,strict=True):
                while spent<cap:
                    attempted[i,j]=True; spent+=1
                    if u[i,j]<p:
                        obs[i,j]=x[i,j]
                    _,c=ab.choose(obs[i:i+1],attempted[i:i+1],w,.1,.4,tie[i:i+1],'resolution',1)
                    if not len(c): break
                    j=c[0]
                if spent==cap: break
            assert np.array_equal(req,attempted)
            assert np.array_equal(final,ab.decision(*ab.bounds(obs,w,.1),.4))


def main():
    selftest()
    rows=[['rep','condition','policy','scheduler','recovery','group','n','allow','deny',
           'unresolved','requests','recovered','touched','cap']]
    old=np.random.SeedSequence(2026121201).spawn(ab.REPS)
    for rep,seed in enumerate(np.random.SeedSequence(ab.ROOT).spawn(ab.REPS)):
        train,calibration,_=old[rep].spawn(3)
        ev,ms,ts,us=seed.spawn(4)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names)=[ab.ro.sample(s,1.) for s in (train,calibration,ev)]
        tx,cx,x=map(ab.cw.orient,(tx,cx,x))
        theta,_,_=ab.cw.fit(tx,ty,False)
        w,_,_=ab.gw.fit(tx,ty,.03,0.)
        models={'F0.03':(w,None),'LR':(theta[1:],theta[0])}
        masks={'mcar_0.3':np.random.default_rng(ms).random(x.shape)<.3,
               'retained_outage':np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)}
        tie,u=np.random.default_rng(ts).random(x.shape),np.random.default_rng(us).random(x.shape)
        groups={'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,
                **{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for policy,(w,b) in models.items():
            cs=ab.fs.score(cx,w,b)
            threshold=ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
            assert threshold is not None and (cs[cy]>=threshold).mean()>=ab.ro.TARGET
            t,bb=(threshold,0.) if b is None else (logit(threshold),b)
            for condition,mask in masks.items():
                for p in (.5,1.):
                    for scheduler in ('breadth','depth'):
                        if scheduler=='breadth':
                            _,d,req,got=ab.acquire(x,mask,w,bb,t,tie,u,'resolution',len(y),p)
                        else:
                            _,d,req,got=depth(x,mask,w,bb,t,tie,u,len(y),p)
                        for g,m in groups.items():
                            counts=[int((m&(d==v)).sum()) for v in (1,-1,0)]
                            assert sum(counts)==m.sum() and m.any()
                            rows.append([rep,condition,policy,scheduler,p,g,int(m.sum()),*counts,
                                         int(req[m].sum()),int(got[m].sum()),int(req[m].any(1).sum()),len(y)])
    assert len(rows)==1+ab.REPS*2*2*2*2*10
    with BASE.with_name(BASE.name+'_results.csv').open('w',newline='') as f:
        csv.writer(f).writerows(rows)


if __name__=='__main__':
    main()
