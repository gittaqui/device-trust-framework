"""Exploratory adaptive conditional acquisition; research only, no live access policy."""
import csv
import heapq
import sys
import numpy as np
from scipy.spatial import cKDTree
from experiments import continuous_lookahead_2026_12_22 as base

ab, COST = base.ab, base.COST
ROOT, BLOCKS, N, K = 2026122901, 3, 500, 81


class ConditionalRanker:
    def __init__(self, train, w):
        self.train, self.w = train, w
        self.contrib = train*w-np.minimum(w, 0)
        self.scale = np.maximum(train.std(0), 1e-8)
        self.trees = {}
        self.fixed = np.random.default_rng(20261229).choice(len(train), K, replace=False)

    def donors(self, row):
        known = ~np.isnan(row)
        if not known.any():
            return self.contrib[self.fixed]
        key = tuple(known)
        if key not in self.trees:
            self.trees[key] = cKDTree(self.train[:, known]/self.scale[known])
        _, ids = self.trees[key].query(row[known]/self.scale[known], k=K, workers=1)
        return self.contrib[ids]

    def rank(self, row, l, h, t, eligible, s, f, cap, horizon):
        z = self.donors(row); a = abs(self.w); q = base.q(s,f)
        best = None
        for j in eligible:
            L,H = l+z[:,j], h-a[j]+z[:,j]
            r = base.resolved(L,H,t); p = q*r.mean()
            score = p/COST[j]
            if horizon == 2:
                for k in eligible:
                    if k == j or COST[j]+COST[k] > cap:
                        continue
                    both = base.resolved(L+z[:,k],H-a[k]+z[:,k],t)
                    fail = base.resolved(l+z[:,k],h-a[k]+z[:,k],t)
                    gain = q*base.q(s+1,f)*(both & ~r).mean()+(1-q)*base.q(s,f+1)*fail.mean()
                    score = max(score,(p+gain)/(COST[j]+COST[k]*(1-p)))
            key = (float(score),float(q*a[j]/COST[j]),-int(j))
            if best is None or key > best:
                best = key
        return best


def acquire(x, mask, w, t, success, cap, train, horizon):
    obs = np.where(mask,np.nan,x); req = np.zeros_like(mask); got = req.copy()
    lo,hi = ab.bounds(obs,w,0); initial = ab.decision(lo,hi,t)
    ranker = ConditionalRanker(train,w); left = cap; heap = []
    def add(i):
        if base.resolved(lo[i],hi[i],t):
            return
        e = np.flatnonzero(mask[i]&~req[i]&(w!=0)&(COST<=left))
        if len(e):
            z = ranker.rank(obs[i],lo[i],hi[i],t,e,int(got[i].sum()),int((req[i]&~got[i]).sum()),left,horizon)
            heapq.heappush(heap,(-z[0],-z[1],i,-z[2]))
    for i in np.flatnonzero(initial==0):
        add(i)
    while heap and left > 0:
        # Priorities of all endpoints can change when two-request plans become unaffordable.
        if left < 2*int(COST.max()):
            heap.clear()
            for i in np.flatnonzero(~base.resolved(lo,hi,t)):
                add(i)
            if not heap:
                break
        _,_,i,j = heapq.heappop(heap)
        assert mask[i,j] and not req[i,j] and COST[j]<=left
        req[i,j]=True; left-=int(COST[j])
        if success[i,j]:
            got[i,j]=True; obs[i,j]=x[i,j]
            lo[i],hi[i] = (v[0] for v in ab.bounds(obs[i:i+1],w,0))
        add(i)
    d = ab.decision(*ab.bounds(obs,w,0),t); full = ab.decision(*ab.bounds(x,w,0),t)
    assert np.array_equal(d[d!=0],full[d!=0]) and np.array_equal(d[initial!=0],initial[initial!=0])
    assert not (req&~mask).any() and not (got&~req).any() and int((req*COST).sum())==cap-left>=0
    assert np.array_equal(np.isnan(obs),mask&~got)
    return d,req,got


def selftest():
    rng=np.random.default_rng(29); x=rng.random((25,8)); train=rng.random((200,8))
    mask=rng.random(x.shape)<.5; fail=np.zeros_like(mask); w=rng.normal(size=8)
    for h in (1,2):
        a=acquire(x,mask,w,.3,fail,35,train,h)
        b=acquire(np.where(mask,1-x,x),mask,w,.3,fail,35,train,h)
        assert all(np.array_equal(v,z) for v,z in zip(a,b))
        assert not acquire(x,mask,w,.3,fail,0,train,h)[1].any()
        d,r,g=acquire(x,mask,w,.3,np.ones_like(mask),1000,train,h)
        assert not (d==0).any() and np.array_equal(r,g)
    # Complementarity: with two equal weights, neither acquisition alone always resolves.
    ranker=ConditionalRanker(np.full((100,8),.4),np.array([.5,.5,0,0,0,0,0,0]))
    row=np.full(8,np.nan)
    assert ranker.rank(row,0,1,.5,[0,1],0,0,3,1)[0]==0
    assert ranker.rank(row,0,1,.5,[0,1],0,0,3,2)[0]>0


def main():
    selftest(); base.selftest()
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(['rep','condition','mode','group','n','allow','deny','unresolved','spent','requests','recovered','untouched_unresolved'])
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(BLOCKS)):
        tr,ca,ev,ms,us,rs=seed.spawn(6)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names)=[ab.ro.sample(s,1.) for s in (tr,ca,ev)]
        tx,cx,x=map(ab.cw.orient,(tx,cx,x)); x,y,names=x[:N],y[:N],names[:N]
        w,_,_=ab.gw.fit(tx,ty,.03,0.)
        cs=ab.fs.score(cx,w,None); t=ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
        assert t is not None and (cs[cy]>=t).mean()>=ab.ro.TARGET
        masks={'mcar':np.random.default_rng(ms).random(x.shape)<.3,'outage':np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)}
        u=np.random.default_rng(us).random(x.shape); mix=np.random.default_rng(rs).random((N,1))
        success=np.where(mix<base.RHO,u[:,:1],u)<.5
        groups={'all':np.ones(N,bool),'safe':y,'unsafe':~y,**{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for condition,mask in masks.items():
            for mode in ('depth_stop','h2','conditional1','conditional2'):
                d,r,g=(acquire(x,mask,w,t,success,2*N,tx,int(mode[-1])) if mode.startswith('conditional') else base.acquire(x,mask,w,t,success,2*N,tx,mode))
                for name,m in groups.items():
                    out.writerow([rep,condition,mode,name,int(m.sum()),int((m&(d==1)).sum()),int((m&(d==-1)).sum()),int((m&(d==0)).sum()),int((r[m]*COST).sum()),int(r[m].sum()),int(g[m].sum()),int((m&(d==0)&~r.any(1)).sum())])


if __name__=='__main__': main()
