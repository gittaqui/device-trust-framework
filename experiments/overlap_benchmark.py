"""Exploratory overlapping synthetic benchmark; run from repository root."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from experiments import observation_error as oe
from experiments.learned_baseline import FEATURES, observe

N = 50_000
SEEDS = (20261271, 20261272, 20261273)
TARGET = .85
# Means are logistic-normal medians in safety orientation, not fitted to a score.
# The final two features are converted back to raw risk before evaluation.
CONTROL = (.90, .80, .85, .78, .85, .85, .80, .80)
SCENARIOS = (
    ('routine', True, .38, (.90,.86,.90,.85,.90,.90,.88,.88)),
    ('benign_drift', True, .12, (.45,.78,.88,.67,.84,.78,.83,.82)),
    ('control_safe', True, .08, CONTROL),
    ('active_incident', False, .10, (.85,.63,.78,.72,.72,.80,.38,.48)),
    ('identity_incident', False, .10, (.88,.82,.40,.82,.87,.85,.74,.48)),
    ('stealth_incident', False, .14, (.92,.75,.75,.83,.86,.87,.65,.63)),
    ('control_unsafe', False, .08, CONTROL),
)
POLICIES = (*oe.POLICIES, 'LR')


def sample(seed, n=N):
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(SCENARIOS), n, p=[s[2] for s in SCENARIOS])
    med = np.asarray([s[3] for s in SCENARIOS])[idx]
    # Common factor induces positive dependence; residuals retain full support.
    z = np.log(med/(1-med)) + .55*rng.standard_normal((n,1)) + .85*rng.standard_normal((n,8))
    x = 1/(1+np.exp(-z))
    x[:, -2:] = 1-x[:, -2:]
    y = np.asarray([s[1] for s in SCENARIOS])[idx]
    names = np.asarray([s[0] for s in SCENARIOS])[idx]
    rows = [dict(zip(FEATURES, v), safe_for_ordinary_access=bool(label), scenario=name)
            for v, label, name in zip(x, y, names, strict=True)]
    assert np.all((x>0)&(x<1))
    return rows, x, y, names


def main():
    _, tx, ty, _ = sample(SEEDS[0])
    cr, cx, cy, _ = sample(SEEDS[1])
    er, ex, ey, names = sample(SEEDS[2])
    model = LogisticRegression(C=1., solver='lbfgs', max_iter=1000, tol=1e-8).fit(tx,ty)
    assert tuple(model.classes_) == (False, True) and model.n_iter_[0]<1000
    cal, ev = observe(cr,cx), observe(er,ex)
    lc, le = model.predict_proba(cx)[:,1], model.predict_proba(ex)[:,1]
    thresholds = {p: oe.select_threshold(oe.inputs(cal,p), TARGET,
                    floor=0 if p in ('B0','B1') else .55) for p in oe.POLICIES}
    thresholds['LR'] = oe.select_threshold(zip(lc,cy,[True]*N),TARGET)
    masks = {'safe':ey,'unsafe':~ey, **{s[0]:names==s[0] for s in SCENARIOS}}
    results = [['policy','threshold','cal_safe_allow','group','n','allow','step_up','deny','not_allow_lr']]
    pred = {}
    for p,t in thresholds.items():
        if t is None:
            results.append([p,'','','infeasible','','','','',''])
            continue
        if p == 'LR':
            c = lc>=t
            d = np.where(le>=t,'ALLOW','NOT_ALLOW_LR')
        else:
            c = oe.decisions(cal,p,t)=='ALLOW'
            d = oe.decisions(ev,p,t)
        rate = float(c[cy].mean())
        assert rate>=TARGET
        pred[p] = d=='ALLOW'
        for group,mask in masks.items():
            counts = [int((d[mask]==v).sum()) for v in ('ALLOW','STEP_UP','DENY','NOT_ALLOW_LR')]
            assert sum(counts)==mask.sum()
            results.append([p,float(t),rate,group,int(mask.sum()),*counts])
    pairs = [['contrast','group','n','a_only_allow','b_only_allow','delta_pp','lo95_pp','hi95_pp']]
    rng = np.random.default_rng(20261274)
    for a,b in (('M1','B0'),('M1','B2'),('M1','LR')):
        if a not in pred or b not in pred:
            continue
        for group,mask in masks.items():
            aa,bb=pred[a][mask],pred[b][mask]
            n=len(aa); u=int((aa&~bb).sum()); v=int((bb&~aa).sum())
            assert u-v==int(aa.sum())-int(bb.sum())
            draws=rng.multinomial(n,np.array([u,v,n-u-v])/n,size=10_000)
            lo,hi=np.quantile(100*(draws[:,0]-draws[:,1])/n,[.025,.975])
            pairs.append([a+'-'+b,group,n,u,v,100*(u-v)/n,lo,hi])
    from pathlib import Path
    oe.write(Path('experiments/overlap_results.csv'),results)
    oe.write(Path('experiments/overlap_pairs.csv'),pairs)


if __name__ == '__main__':
    main()
