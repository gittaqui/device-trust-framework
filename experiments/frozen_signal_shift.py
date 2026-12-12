"""Research-only frozen-policy signal relevance shift; synthetic data only."""
from pathlib import Path
import numpy as np
from scipy.special import expit, logit
from experiments import constrained_weights as cw, governance_weights as gw
from experiments import repeated_overlap as ro, observation_error as oe

ROOT = 2026121101
R = 30
STRENGTH = 1.0
DROP = 1.5
RETAINED = (2, 6, 7)
DISCARDED = (0, 1, 3, 4, 5)
CONDITIONS = ('clean', 'new_signature', 'old_signature_loss', 'replacement',
              'benign_degradation', 'replacement_with_benign')


def shift(x, y, names, condition):
    """Change scenario locations in safety-logit space; keep labels/noise fixed."""
    if condition not in CONDITIONS:
        raise ValueError('unknown condition')
    out = x.copy()
    unsafe = ~y & (names != 'control_unsafe')
    safe = y & (names != 'control_safe')
    if condition in ('new_signature', 'replacement', 'replacement_with_benign'):
        ix = np.ix_(unsafe, DISCARDED)
        out[ix] = expit(logit(x[ix])-DROP)
    if condition in ('old_signature_loss', 'replacement', 'replacement_with_benign'):
        for name, label, _, median in ro.ob.SCENARIOS:
            if not label and name != 'control_unsafe':
                ix = np.ix_(names == name, RETAINED)
                delta = (logit(np.array(ro.ob.CONTROL))-logit(np.array(median)))[list(RETAINED)]
                out[ix] = expit(logit(x[ix])+delta)
    if condition in ('benign_degradation', 'replacement_with_benign'):
        ix = np.ix_(safe, DISCARDED)
        out[ix] = expit(logit(x[ix])-DROP)
    return out


def score(x, beta, intercept):
    return np.clip(x@beta, 0, 1) if intercept is None else expit(intercept+x@beta)


def main():
    cw.selftest()
    gw.selftest()
    rows = [['rep','condition','policy','group','n','allow']]
    pairs = [['rep','condition','policy','group','n','a_only','nn_only','delta_pp']]
    calibration = [['rep','policy','threshold','safe_allow',*gw.NAMES]]
    for rep, seed in enumerate(np.random.SeedSequence(ROOT).spawn(R)):
        (_,tx,ty,_), (_,cx,cy,_), (_,ex,ey,names) = [ro.sample(s,STRENGTH) for s in seed.spawn(3)]
        tx,cx,ex = map(cw.orient,(tx,cx,ex))
        u,_,_ = cw.fit(tx,ty,False)
        models = {'fixed':(gw.PRIOR,None), 'LR':(u[1:],u[0])}
        for floor in (0., .01, .03, .05):
            w,_,_ = gw.fit(tx,ty,floor,0.)
            models['NN' if floor == 0 else f'F{floor:.2f}'] = (w,None)
        thresholds = {}
        for p,(beta,b) in models.items():
            cs = score(cx,beta,b)
            t = oe.select_threshold(zip(cs,cy,[True]*len(cy)),ro.TARGET)
            assert t is not None and (cs[cy]>=t).mean()>=ro.TARGET
            thresholds[p] = t
            calibration.append([rep,p,t,(cs[cy]>=t).mean(),*beta])
        masks = {'safe':ey,'unsafe':~ey,**{s[0]:names==s[0] for s in ro.ob.SCENARIOS}}
        clean = {p:score(ex,*m)>=thresholds[p] for p,m in models.items()}
        for condition in CONDITIONS:
            x = shift(ex,ey,names,condition)
            assert np.all((x>0)&(x<1))
            assert np.array_equal(x[np.char.startswith(names,'control_')],ex[np.char.startswith(names,'control_')])
            pred = {p:score(x,*m)>=thresholds[p] for p,m in models.items()}
            if condition == 'clean':
                assert np.array_equal(x,ex)
                assert all(np.array_equal(pred[p],clean[p]) for p in models)
            if condition in ('new_signature','old_signature_loss','replacement'):
                assert np.array_equal(x[ey],ex[ey])
                assert all(np.array_equal(pred[p][ey],clean[p][ey]) for p in models)
            if condition == 'benign_degradation':
                assert np.array_equal(x[~ey],ex[~ey])
            for p,a in pred.items():
                for group,mask in masks.items():
                    aa,bb = a[mask],pred['NN'][mask]
                    n,k = len(aa),int(aa.sum())
                    assert n>0 and 0<=k<=n
                    rows.append([rep,condition,p,group,n,k])
                    if p != 'NN':
                        i,j = int((aa&~bb).sum()),int((bb&~aa).sum())
                        assert i-j==k-int(bb.sum())
                        pairs.append([rep,condition,p,group,n,i,j,100*(i-j)/n])
    out = Path('experiments')
    for name,data in [('results',rows),('pairs',pairs),('calibration',calibration)]:
        oe.write(out/f'frozen_signal_shift_{name}.csv',data)


if __name__ == '__main__':
    main()
