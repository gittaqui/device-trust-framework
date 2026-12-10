"""Research-only monotone weight learning; run from repository root as a module."""
from pathlib import Path
import numpy as np
from scipy.optimize import minimize, check_grad
from scipy.special import expit
from experiments import repeated_overlap as ro, observation_error as oe
from experiments.learned_baseline import FEATURES, observe

ROOT = 2026120901
TARGET = ro.TARGET


def orient(x):
    z = x.copy()
    z[:, -2:] = 1-z[:, -2:]
    return z


def objective(theta, x, y):
    b, w = theta[0], theta[1:]
    logits = b+x@w
    residual = expit(logits)-y
    loss = np.mean(np.logaddexp(0, logits)-y*logits)+.5*(w@w)/len(y)
    grad = np.r_[residual.mean(), (x.T@residual+w)/len(y)]
    return loss, grad


def fit(x, y, constrained):
    bounds = [(None, None)]+[(0, None) if constrained else (None, None)]*x.shape[1]
    r = minimize(objective, np.zeros(x.shape[1]+1), args=(x,y), jac=True,
                 method='L-BFGS-B', bounds=bounds,
                 options={'maxiter': 2000, 'gtol': 1e-9, 'ftol': 1e-14})
    assert r.success and np.isfinite(r.fun)
    g = r.jac.copy()
    if constrained:
        assert np.all(r.x[1:] >= 0)
        g[1:] = np.where((r.x[1:] == 0)&(g[1:] > 0), 0, g[1:])
    error = float(np.max(np.abs(g)))
    assert error < 1e-6
    return r.x, float(r.fun), error


def selftest():
    rng = np.random.default_rng(111)
    x = rng.random((400,8))
    y = rng.random(400) < expit(3*x[:,0]-5*x[:,1])
    assert check_grad(lambda t: objective(t,x,y)[0], lambda t: objective(t,x,y)[1], rng.normal(size=9)) < 1e-6
    u, ul, _ = fit(x,y,False)
    c, cl, _ = fit(x,y,True)
    assert u[2] < 0 and c[2] == 0 and ul <= cl+1e-9
    w = c[1:]/c[1:].sum()
    assert np.isclose(w.sum(),1) and np.all(w >= 0)
    assert np.all((np.minimum(x+.01,1)@w) >= x@w-1e-15)
    # Independently verify the unconstrained objective against sklearn C=1.
    from sklearn.linear_model import LogisticRegression
    lr = LogisticRegression(C=1., solver='lbfgs', max_iter=2000, tol=1e-10).fit(x,y)
    assert np.max(np.abs(np.r_[lr.intercept_,lr.coef_[0]]-u)) < 1e-4


def main():
    selftest()
    results = [['strength','rep','policy','threshold','cal_safe_allow','group','n','allow']]
    pairs = [['strength','rep','contrast','group','n','a_only','b_only','delta_pp']]
    weights = [['strength','rep','feature','unconstrained_coef','constrained_coef','normalized_weight']]
    diagnostics = [['strength','rep','unconstrained_loss','constrained_loss','unconstrained_kkt','constrained_kkt']]
    for strength, root in zip(ro.REGIMES,np.random.SeedSequence(ROOT).spawn(len(ro.REGIMES)),strict=True):
        for rep, seed in enumerate(root.spawn(ro.R)):
            (_, tx, ty, _), (cr,cx,cy,_), (er,ex,ey,names) = [ro.sample(s,strength) for s in seed.spawn(3)]
            tx,cx,ex = map(orient,(tx,cx,ex))
            u,ul,ug = fit(tx,ty,False)
            c,cl,cg = fit(tx,ty,True)
            assert ul <= cl+1e-8 and c[1:].sum() > 0
            w = c[1:]/c[1:].sum()
            diagnostics.append([strength,rep,ul,cl,ug,cg])
            for f,a,b,v in zip((*FEATURES[:-2],'threat_safety','anomaly_safety'),u[1:],c[1:],w,strict=True):
                weights.append([strength,rep,f,a,b,v])
            # Recover original raw-risk orientation for the existing policies.
            cal,ev = observe(cr,orient(cx)),observe(er,orient(ex))
            pred = {}
            masks = {'safe':ey,'unsafe':~ey,**{s[0]:names==s[0] for s in ro.ob.SCENARIOS}}
            for p in ('B2','M1','LR','NN'):
                if p in ('B2','M1'):
                    ci,ei = oe.inputs(cal,p),oe.inputs(ev,p)
                    floor = .55
                else:
                    cs,es = (expit(u[0]+cx@u[1:]),expit(u[0]+ex@u[1:])) if p=='LR' else (np.clip(cx@w,0,1),np.clip(ex@w,0,1))
                    ci,ei = list(zip(cs,cy,[True]*len(cy))),list(zip(es,ey,[True]*len(ey)))
                    floor = 0.
                t = oe.select_threshold(ci,TARGET,floor=floor)
                if t is None:
                    results.append([strength,rep,p,'','','infeasible','',''])
                    continue
                ca = np.array([ok and s>=t for s,_,ok in ci])
                ea = np.array([ok and s>=t for s,_,ok in ei])
                assert ca[cy].mean() >= TARGET
                if p in ('B2','M1'):
                    assert np.array_equal(ea,oe.decisions(ev,p,t)=='ALLOW')
                pred[p] = ea
                for group,mask in masks.items():
                    assert mask.sum() > 0
                    results.append([strength,rep,p,t,ca[cy].mean(),group,int(mask.sum()),int(ea[mask].sum())])
            for a,b in (('NN','B2'),('NN','LR'),('NN','M1')):
                if a not in pred or b not in pred:
                    continue
                for group,mask in masks.items():
                    aa,bb = pred[a][mask],pred[b][mask]
                    i,j = int((aa&~bb).sum()),int((bb&~aa).sum())
                    assert i-j == int(aa.sum())-int(bb.sum())
                    pairs.append([strength,rep,a+'-'+b,group,len(aa),i,j,100*(i-j)/len(aa)])
    out = Path('experiments')
    for name, rows in [('results',results),('pairs',pairs),('weights',weights),('diagnostics',diagnostics)]:
        oe.write(out/f'constrained_weights_{name}.csv',rows)


if __name__ == '__main__':
    main()
