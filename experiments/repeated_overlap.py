"""Repeated synthetic overlap benchmark; run from repository root."""
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from experiments import overlap_benchmark as ob
from experiments import observation_error as oe
from experiments.learned_baseline import FEATURES, observe

N, R = 5000, 20
REGIMES = (0.5, 1.0, 1.5)
ROOT_SEED = 20261208
TARGET = ob.TARGET


def sample(seed, strength):
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(ob.SCENARIOS), N, p=[s[2] for s in ob.SCENARIOS])
    med = np.asarray([s[3] for s in ob.SCENARIOS])[idx]
    center = np.log(np.asarray(ob.CONTROL)/(1-np.asarray(ob.CONTROL)))
    z = center + strength*(np.log(med/(1-med))-center)
    z += .55*rng.standard_normal((N, 1)) + .85*rng.standard_normal((N, 8))
    x = 1/(1+np.exp(-z))
    x[:, -2:] = 1-x[:, -2:]
    y = np.asarray([s[1] for s in ob.SCENARIOS])[idx]
    names = np.asarray([s[0] for s in ob.SCENARIOS])[idx]
    rows = [dict(zip(FEATURES, v), safe_for_ordinary_access=bool(label), scenario=name)
            for v, label, name in zip(x, y, names, strict=True)]
    return rows, x, y, names


def main():
    records = [['strength','rep','policy','threshold','cal_safe_allow','group','n','allow','step_up','deny','lr_non_allow']]
    pairs = [['strength','rep','contrast','group','n','a_only','b_only','delta_pp']]
    summary = [['strength','contrast','group','n_feasible','mean_delta_pp','sd_pp','mcse_pp','min_pp','max_pp']]
    for strength, regime_seed in zip(REGIMES, np.random.SeedSequence(ROOT_SEED).spawn(len(REGIMES)), strict=True):
        deltas = {}
        for rep, seed in enumerate(regime_seed.spawn(R)):
            (_, tx, ty, _), (cr, cx, cy, _), (er, ex, ey, names) = [sample(s, strength) for s in seed.spawn(3)]
            lr = LogisticRegression(C=1., solver='lbfgs', max_iter=1000, tol=1e-8).fit(tx, ty)
            assert tuple(lr.classes_) == (False, True) and lr.n_iter_[0] < 1000
            cal, ev = observe(cr, cx), observe(er, ex)
            lc, le = lr.predict_proba(cx)[:, 1], lr.predict_proba(ex)[:, 1]
            thresholds = {p: oe.select_threshold(oe.inputs(cal,p), TARGET, floor=0 if p in ('B0','B1') else .55) for p in oe.POLICIES}
            thresholds['LR'] = oe.select_threshold(zip(lc,cy,[True]*N),TARGET)
            masks = {'safe':ey, 'unsafe':~ey, **{s[0]:names==s[0] for s in ob.SCENARIOS}}
            preds = {}
            for p,t in thresholds.items():
                if t is None:
                    records.append([strength,rep,p,'','','infeasible','','','','',''])
                    continue
                if p == 'LR':
                    c = lc >= t
                    d = np.where(le >= t,'ALLOW','NOT_ALLOW_LR')
                else:
                    c = oe.decisions(cal,p,t) == 'ALLOW'
                    d = oe.decisions(ev,p,t)
                rate = float(c[cy].mean())
                assert rate >= TARGET
                preds[p] = d == 'ALLOW'
                for group, mask in masks.items():
                    counts = [int((d[mask]==v).sum()) for v in ('ALLOW','STEP_UP','DENY','NOT_ALLOW_LR')]
                    assert sum(counts) == mask.sum()
                    records.append([strength,rep,p,t,rate,group,int(mask.sum()),*counts])
            for a,b in (('M1','B0'),('M1','B2'),('M1','LR')):
                if a not in preds or b not in preds:
                    continue
                for group,mask in masks.items():
                    aa,bb = preds[a][mask],preds[b][mask]
                    n = len(aa)
                    u,v = int((aa&~bb).sum()),int((bb&~aa).sum())
                    assert n > 0 and u-v == int(aa.sum())-int(bb.sum())
                    delta = 100*(u-v)/n
                    pairs.append([strength,rep,a+'-'+b,group,n,u,v,delta])
                    deltas.setdefault((a+'-'+b,group),[]).append(delta)
        for (contrast,group), values in sorted(deltas.items()):
            x = np.asarray(values)
            sd = float(x.std(ddof=1)) if len(x)>1 else float('nan')
            summary.append([strength,contrast,group,len(x),float(x.mean()),sd,sd/np.sqrt(len(x)),float(x.min()),float(x.max())])
    out = Path('experiments')
    oe.write(out/'repeated_overlap_results.csv',records)
    oe.write(out/'repeated_overlap_pairs.csv',pairs)
    oe.write(out/'repeated_overlap_summary.csv',summary)


if __name__ == '__main__':
    main()
