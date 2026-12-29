"""Exploratory actual-prevalence pilot using the unchanged Dec 24 first-round policies."""
import csv
import hashlib
import sys
import numpy as np
from experiments import first_round_completion_2026_12_24 as fr
from experiments import fleet_inference_2026_12_27 as fi

ROOT, BLOCKS, N = 2026122801, 5, 5000
ab = fr.ab


def fleet(seed, p):
    """Exact class counts; unchanged within-class scenario mixture and signal law."""
    rng = np.random.default_rng(seed)
    sc = ab.ro.ob.SCENARIOS
    labels = np.array([s[1] for s in sc]); probs = np.array([s[2] for s in sc])
    nu = int(p*N)
    assert nu == p*N
    ix = []
    for safe, n in ((True,N-nu),(False,nu)):
        ids = np.flatnonzero(labels == safe)
        ix.extend(rng.choice(ids,n,p=probs[ids]/probs[ids].sum()))
    ix = rng.permutation(ix)
    med = np.asarray([s[3] for s in sc])[ix]
    z = np.log(med/(1-med)) + .55*rng.standard_normal((N,1)) + .85*rng.standard_normal((N,8))
    # Safety-oriented coordinates, as after cw.orient in the Dec 24 benchmark.
    x = 1/(1+np.exp(-z)); y = labels[ix]
    assert (~y).sum() == nu and np.all((x>0)&(x<1))
    return x,y


def run():
    fr.selftest(); fi.selftest()
    out = csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(('rep','prevalence','condition','mode','group','n','allow','deny','unresolved','spent','untouched_unresolved','fleet_sha256','model_sha256'))
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(BLOCKS)):
        tr,ca,*evals = seed.spawn(2+len(fi.PREVALENCES))
        _,tx,ty,_ = ab.ro.sample(tr,1.); _,cx,cy,_ = ab.ro.sample(ca,1.)
        tx,cx = map(ab.cw.orient,(tx,cx)); w,_,_ = ab.gw.fit(tx,ty,.03,0.)
        cs = ab.fs.score(cx,w,None); t = ab.oe.select_threshold(zip(cs,cy,[True]*len(cy)),ab.ro.TARGET)
        assert t is not None and (cs[cy]>=t).mean()>=ab.ro.TARGET
        model_hash = hashlib.sha256(np.r_[w,t].astype('<f8').tobytes()).hexdigest()
        for p,ev in zip(fi.PREVALENCES,evals,strict=True):
            es,ms,us,ds = ev.spawn(4)
            x,y = fleet(es,p); mask = np.random.default_rng(ms).random(x.shape)<.3
            success = np.random.default_rng(us).random(x.shape)<.5
            digest = hashlib.sha256(x.astype('<f8').tobytes()+y.tobytes()+mask.tobytes()+success.tobytes()).hexdigest()
            obs = np.where(mask,np.nan,x)
            best = fr.candidates(tx,obs,w,t,np.random.default_rng(ds))
            for mode,label in ((0,'marginal'),(2,'conditional')):
                req = fr.allocate(best,mode,N)
                d,spent,_ = fr.replay(x,obs,w,t,success,req,N)
                for group,m in (('safe',y),('unsafe',~y)):
                    counts = [int((m&(d==v)).sum()) for v in (1,-1,0)]
                    assert sum(counts)==m.sum()
                    out.writerow((rep,str(p),'mcar',label,group,int(m.sum()),*counts,int(spent[m].sum()),int((m&(d==0)&(spent==0)).sum()),digest,model_hash))


if __name__ == '__main__': run()
