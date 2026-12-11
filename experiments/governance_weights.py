"""Exploratory governance constraints; run python -m experiments.governance_weights."""
from pathlib import Path
import numpy as np
from scipy.optimize import minimize, check_grad
from scipy.special import expit
from experiments import constrained_weights as cw, repeated_overlap as ro, observation_error as oe
from experiments.learned_baseline import FEATURES
from src.trust_model import DEFAULT_WEIGHTS

NAMES = (*FEATURES[:-2], 'threat_safety', 'anomaly_safety')
PRIOR = np.array([DEFAULT_WEIGHTS[k] for k in NAMES])
CONFIGS = ((0.,0.),(.01,0.),(.03,0.),(.05,0.),(0.,.01),(.03,.01),(.03,.1))


def transform(floor):
    d = len(PRIOR)
    if not 0 <= floor < 1/d:
        raise ValueError('invalid normalized weight floor')
    return (1-d*floor)*np.eye(d)+floor*np.ones((d,d))


def objective(theta, x, y, a, lam):
    beta = a @ theta[1:]
    loss, grad = cw.objective(np.r_[theta[0], beta], x, y)
    # Convex prior-direction penalty; not a penalty on normalized weights.
    deviation = beta-PRIOR*beta.sum()
    g = grad[1:]+lam*(deviation-PRIOR@deviation)
    return loss+.5*lam*(deviation@deviation), np.r_[grad[0], a.T@g]


def fit(x, y, floor, lam):
    if lam < 0 or not np.isfinite(lam):
        raise ValueError('invalid prior penalty')
    a = transform(floor)
    r = minimize(objective, np.zeros(x.shape[1]+1), args=(x,y,a,lam),
                 jac=True, method='L-BFGS-B', bounds=[(None,None)]+[(0,None)]*x.shape[1],
                 options={'maxiter':2000,'gtol':1e-9,'ftol':1e-14})
    g = r.jac.copy()
    g[1:] = np.where((r.x[1:]==0)&(g[1:]>0),0,g[1:])
    error = float(np.max(np.abs(g)))
    beta = a@r.x[1:]
    assert r.success and np.isfinite(r.fun) and error < 1e-6 and beta.sum()>0
    w = beta/beta.sum()
    assert np.isclose(w.sum(),1) and np.min(w)>=floor-1e-12
    return w, float(r.fun), error


def selftest():
    rng = np.random.default_rng(1210)
    x = rng.random((400,8))
    y = rng.random(400)<expit(4*x[:,0]-5*x[:,1])
    a = transform(.03)
    assert check_grad(lambda t: objective(t,x,y,a,.1)[0],
                      lambda t: objective(t,x,y,a,.1)[1],rng.normal(size=9))<1e-6
    ref, loss, _ = cw.fit(x,y,True)
    w, actual, _ = fit(x,y,0,0)
    assert abs(actual-loss)<1e-10 and np.allclose(w,ref[1:]/ref[1:].sum(),atol=1e-6)
    for floor,lam in CONFIGS:
        w,_,_ = fit(x,y,floor,lam)
        assert np.all(np.minimum(x+.01,1)@w>=x@w-1e-12)
    assert np.allclose(transform(.03).sum(axis=0),1)


def main():
    selftest()
    results = [['strength','rep','policy','threshold','cal_safe_allow','group','n','allow']]
    weights = [['strength','rep','policy','feature','weight']]
    diagnostics = [['strength','rep','policy','loss','projected_gradient','min_weight','prior_l2']]
    pairs = [['strength','rep','policy','group','n','a_only','b_only','delta_pp']]
    for strength,root in zip(ro.REGIMES,np.random.SeedSequence(cw.ROOT).spawn(len(ro.REGIMES)),strict=True):
        for rep,seed in enumerate(root.spawn(ro.R)):
            (_,tx,ty,_),(_,cx,cy,_),(_,ex,ey,names) = [ro.sample(s,strength) for s in seed.spawn(3)]
            tx,cx,ex = map(cw.orient,(tx,cx,ex))
            u,_,_ = cw.fit(tx,ty,False)
            scores = {'LR':(expit(u[0]+cx@u[1:]),expit(u[0]+ex@u[1:]))}
            for floor,lam in CONFIGS:
                p = f'F{floor:.2f}_L{lam:.2f}'
                w,loss,error = fit(tx,ty,floor,lam)
                diagnostics.append([strength,rep,p,loss,error,w.min(),np.linalg.norm(w-PRIOR)])
                weights.extend([strength,rep,p,k,v] for k,v in zip(NAMES,w,strict=True))
                scores[p] = (np.clip(cx@w,0,1),np.clip(ex@w,0,1))
            masks = {'safe':ey,'unsafe':~ey,**{s[0]:names==s[0] for s in ro.ob.SCENARIOS}}
            pred = {}
            for p,(cs,es) in scores.items():
                t = oe.select_threshold(zip(cs,cy,[True]*len(cy)),ro.TARGET)
                assert t is not None and (cs[cy]>=t).mean()>=ro.TARGET
                pred[p] = es>=t
                for group,mask in masks.items():
                    assert mask.any()
                    results.append([strength,rep,p,t,(cs[cy]>=t).mean(),group,int(mask.sum()),int(pred[p][mask].sum())])
            for p,a in pred.items():
                if p=='F0.00_L0.00':
                    continue
                b = pred['F0.00_L0.00']
                for group,mask in masks.items():
                    aa,bb = a[mask],b[mask]
                    i,j = int((aa&~bb).sum()),int((bb&~aa).sum())
                    assert i-j==int(aa.sum())-int(bb.sum())
                    pairs.append([strength,rep,p,group,len(aa),i,j,100*(i-j)/len(aa)])
    for name,rows in [('results',results),('weights',weights),('diagnostics',diagnostics),('pairs',pairs)]:
        oe.write(Path('experiments')/f'governance_weights_{name}.csv',rows)


if __name__=='__main__':
    main()
