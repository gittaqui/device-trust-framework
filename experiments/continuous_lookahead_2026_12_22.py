"""Exploratory continuous-feature pilot; no live authorization logic."""
import csv
import heapq
import sys
import numpy as np
from experiments import recovery_stop_2026_12_18 as rs

ab, COST = rs.ab, rs.COST
ROOT, REPS, RHO = 2026122201, 5, .5


def q(s, f):
    i = (1-RHO)*2.**(-s-f)
    p, m = RHO/2*(f==0), RHO/2*(s==0)
    return (i/2+p)/(i+p+m)


def resolved(l,h,t):
    return (l>=t)|(h<t)


def rank(l,h,t,a,nodes,eligible,s,f,cap,horizon):
    """Fixed-second-feature two-step plan, conditional on remaining unresolved.
    Score is expected resolution divided by expected spend; replan after request.
    Independent training-marginal quantiles approximate continuous completions.
    """
    best=None
    for j in eligible:
        if COST[j]>cap: continue
        L,H=l+nodes[j],h-a[j]+nodes[j]
        r=resolved(L,H,t)
        p=q(s,f)*r.mean()
        score=p/COST[j]
        if horizon==2:
            for k in eligible:
                if j==k or COST[j]+COST[k]>cap: continue
                both=resolved(L[:,None]+nodes[k],H[:,None]-a[k]+nodes[k],t)
                fail=resolved(l+nodes[k],h-a[k]+nodes[k],t)
                gain=q(s,f)*q(s+1,f)*(both & ~r[:,None]).mean()+(1-q(s,f))*q(s,f+1)*fail.mean()
                score=max(score,(p+gain)/(COST[j]+COST[k]*(1-p)))
        key=(float(score),float(q(s,f)*a[j]/COST[j]),-int(j))
        if best is None or key>best: best=key
    return best


def acquire(x,mask,w,t,success,cap,train,mode):
    obs=np.where(mask,np.nan,x); req=np.zeros_like(mask); got=req.copy()
    lo,hi=ab.bounds(obs,w,0); initial=ab.decision(lo,hi,t); a=abs(w)
    nodes=np.quantile(np.where(w>=0,train,1-train)*a,(np.arange(9)+.5)/9,axis=0).T
    left=cap
    def priority(i):
        if resolved(lo[i],hi[i],t): return None
        e=np.flatnonzero(mask[i]&~req[i]&(a>0)&(COST<=left))
        if mode=='depth_stop':
            if (req[i]&~got[i]).any(): return None
            return max(((float((np.clip((lo[i]+a[j]-t)/a[j],0,1)+np.clip((t-hi[i]+a[j])/a[j],0,1))/COST[j]),float(a[j]/COST[j]),-int(j)) for j in e),default=None)
        return rank(lo[i],hi[i],t,a,nodes,e,int(got[i].sum()),int((req[i]&~got[i]).sum()),left,int(mode[-1]))
    def request(i,j):
        nonlocal left
        assert mask[i,j] and not req[i,j] and COST[j]<=left
        req[i,j]=True; left-=int(COST[j])
        if success[i,j]:
            got[i,j]=True; obs[i,j]=x[i,j]
            v=w[j]*x[i,j]-min(w[j],0); lo[i]+=v; hi[i]+=v-a[j]
    if mode=='depth_stop':
        order=[(z,i) for i in np.flatnonzero(initial==0) if (z:=priority(i)) is not None]
        for _,i in sorted(order,key=lambda z:(z[0],-z[1]),reverse=True):
            while left>0 and (z:=priority(i)) is not None: request(i,-z[2])
    elif mode!='none':
        heap=[]
        def add(i):
            z=priority(i)
            if z is not None: heapq.heappush(heap,(-z[0],-z[1],i,-z[2]))
        for i in np.flatnonzero(initial==0): add(i)
        while heap and left>0:
            if left<2*int(COST.max()):
                heap.clear()
                for i in np.flatnonzero(~resolved(lo,hi,t)): add(i)
                if not heap: break
            _,_,i,j=heapq.heappop(heap); request(i,j); add(i)
    d=ab.decision(*ab.bounds(obs,w,0),t); full=ab.decision(*ab.bounds(x,w,0),t)
    assert np.array_equal(d[d!=0],full[d!=0]) and np.array_equal(d[initial!=0],initial[initial!=0])
    assert not (req&~mask).any() and not (got&~req).any() and int((req*COST).sum())==cap-left>=0
    return d,req,got


def selftest():
    assert (q(0,0),q(1,0),q(0,1))==(.5,.75,.25)
    a=np.ones(8); nodes=np.full((8,9),.5)
    assert rank(0,2,1,a,nodes,[0,1],0,0,8,1)[0]==0
    assert rank(0,2,1,a,nodes,[0,1],0,0,8,2)[0]>0
    rng=np.random.default_rng(22); x=rng.random((20,8)); mask=rng.random(x.shape)<.4
    train=rng.random((200,8)); w=rng.normal(size=8); fail=np.zeros_like(mask)
    for mode in ('none','depth_stop','h1','h2'):
        d,r,g=acquire(x,mask,w,.3,fail,30,train,mode)
        z=acquire(np.where(mask,1-x,x),mask,w,.3,fail,30,train,mode)
        assert np.array_equal(r,z[1]) and np.array_equal(d,z[0]) and not g.any()
        assert not acquire(x,mask,w,.3,fail,0,train,mode)[1].any()


def main():
    selftest(); out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(['rep','mode','group','n','allow','deny','unresolved','spent','requests','recovered','untouched_unresolved'])
    old=np.random.SeedSequence(2026121201).spawn(REPS)
    for rep,seed in enumerate(np.random.SeedSequence(ROOT).spawn(REPS)):
        train,cal,_=old[rep].spawn(3); ev,us,ms=seed.spawn(3)
        (_,tx,ty,_),(_,cx,cy,_),(_,x,y,names)=[ab.ro.sample(s,1.) for s in (train,cal,ev)]
        tx,cx,x=map(ab.cw.orient,(tx,cx,x)); w,_,_=ab.gw.fit(tx,ty,.03,0.)
        cs=ab.fs.score(cx,w,None); t=ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
        assert t is not None and (cs[cy]>=t).mean()>=ab.ro.TARGET
        mask=np.broadcast_to(np.isin(np.arange(8),ab.fs.RETAINED),x.shape)
        u=np.random.default_rng(us).random(x.shape); mix=np.random.default_rng(ms).random((len(x),1))
        success=np.where(mix<RHO,u[:,:1],u)<.5
        groups={'all':np.ones(len(y),bool),'safe':y,'unsafe':~y,**{s[0]:names==s[0] for s in ab.ro.ob.SCENARIOS}}
        for mode in ('none','depth_stop','h1','h2'):
            d,r,g=acquire(x,mask,w,t,success,2*len(x),tx,mode)
            for name,m in groups.items():
                out.writerow([rep,mode,name,int(m.sum()),int((m&(d==1)).sum()),int((m&(d==-1)).sum()),int((m&(d==0)).sum()),int((r[m]*COST).sum()),int(r[m].sum()),int(g[m].sum()),int((m&(d==0)&~r.any(1)).sum())])


if __name__=='__main__': main()
