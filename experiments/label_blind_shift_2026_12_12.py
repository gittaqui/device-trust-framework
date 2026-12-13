"""Synthetic label-blind telemetry shifts; no production policy changes."""
import numpy as np
from scipy.optimize import minimize, check_grad
from scipy.special import expit, logit, logsumexp
from experiments import constrained_weights as cw, governance_weights as gw
from experiments import repeated_overlap as ro, frozen_signal_shift as fs
from experiments import observation_error as oe
from pathlib import Path

ROOT, REPS, TAU = 2026121201, 30, .05
FAMILIES = ('down', 'up', 'attenuate', 'combined')
SEVERITIES = (.5, 1., 1.5)
TRAIN = (('clean',0.), ('down',.75), ('up',.75), ('attenuate',.75))
TEST = (('clean',0.),) + tuple((f,a) for f in FAMILIES for a in SEVERITIES)


def shift(x, family, magnitude):
    """Same map for every row: no label or scenario argument."""
    if family not in ('clean', *FAMILIES) or magnitude < 0:
        raise ValueError('invalid shift')
    z = x.copy()
    if family in ('down','up','combined'):
        j = list(fs.DISCARDED)
        z[:,j] = expit(logit(x[:,j]) + (magnitude if family=='up' else -magnitude))
    if family in ('attenuate','combined'):
        j = list(fs.RETAINED)
        center = logit(np.asarray(ro.ob.CONTROL)[j])
        z[:,j] = expit(center + np.exp(-magnitude)*(logit(x[:,j])-center))
    return z


def objective(theta, envs, y, robust):
    """Uniform or entropy-smoothed maximum environment risk; common L2."""
    b, w = theta[0], theta[1:]
    losses, gradients = [], []
    for x in envs:
        z = b+x@w
        r = expit(z)-y
        losses.append(np.mean(np.logaddexp(0,z)-y*z))
        gradients.append(np.r_[r.mean(),x.T@r/len(y)])
    losses = np.asarray(losses)
    if robust:
        a = losses/TAU
        risk = TAU*(logsumexp(a)-np.log(len(envs)))
        weights = np.exp(a-logsumexp(a))
    else:
        risk, weights = losses.mean(), np.full(len(envs),1/len(envs))
    return risk+(w@w)/(2*len(y)), weights@np.array(gradients)+np.r_[0,w/len(y)]


def fit(envs,y,robust):
    r = minimize(objective,np.zeros(envs[0].shape[1]+1),args=(envs,y,robust),
                 jac=True,method='L-BFGS-B',options={'maxiter':2000,'gtol':1e-9,'ftol':1e-14})
    err = float(np.max(np.abs(r.jac)))
    assert r.success and np.isfinite(r.fun) and err<1e-6
    return r.x,err


def selftest():
    rng=np.random.default_rng(1212)
    x=rng.uniform(.01,.99,(200,8)); y=rng.random(200)<expit(3*x[:,0]-2*x[:,1])
    envs=[shift(x,*s) for s in TRAIN]
    assert np.array_equal(shift(x,'clean',0),x)
    for f,a in TEST:
        xx=shift(x,f,a)
        assert np.all((xx>0)&(xx<1))
        assert np.array_equal(shift(x[::-1],f,a),xx[::-1])
    for robust in (False,True):
        assert check_grad(lambda t:objective(t,envs,y,robust)[0],
                          lambda t:objective(t,envs,y,robust)[1],rng.normal(size=9))<1e-6
        r,_=fit([x],y,robust)
        ref,_,_=cw.fit(x,y,False)
        assert np.allclose(r,ref,atol=1e-5)


def main():
    selftest()
    rows=[['rep','family','magnitude','policy','group','n','allow']]
    pairs=[['rep','family','magnitude','policy','group','n','a_only','nn_only','delta_pp']]
    cal=[['rep','policy','threshold','safe_allow','intercept',*gw.NAMES]]
    diag=[['rep','policy','gradient_max']]
    for rep,seed in enumerate(np.random.SeedSequence(ROOT).spawn(REPS)):
        (_,tx,ty,_),(_,cx,cy,_),(_,ex,ey,names)=[ro.sample(s,1.) for s in seed.spawn(3)]
        tx,cx,ex=map(cw.orient,(tx,cx,ex))
        u,_,err=cw.fit(tx,ty,False)
        models={'fixed':(gw.PRIOR,None),'LR':(u[1:],u[0])}
        diag.append([rep,'LR',err])
        for f in (0.,.03,.05):
            w,_,err=gw.fit(tx,ty,f,0.)
            p='NN' if f==0 else f'F{f:.2f}'
            models[p]=(w,None); diag.append([rep,p,err])
        envs=[shift(tx,*s) for s in TRAIN]
        for p,robust in [('AUG',False),('ROB',True)]:
            u,err=fit(envs,ty,robust)
            models[p]=(u[1:],u[0]); diag.append([rep,p,err])
        thresholds={}
        for p,(w,b) in models.items():
            cs=fs.score(cx,w,b)
            t=oe.select_threshold(zip(cs,cy,[True]*len(cy)),ro.TARGET)
            assert t is not None and (cs[cy]>=t).mean()>=ro.TARGET
            thresholds[p]=t
            cal.append([rep,p,t,(cs[cy]>=t).mean(),'' if b is None else b,*w])
        masks={'safe':ey,'unsafe':~ey,**{s[0]:names==s[0] for s in ro.ob.SCENARIOS}}
        for f,a in TEST:
            x=shift(ex,f,a)
            pred={p:fs.score(x,*m)>=thresholds[p] for p,m in models.items()}
            for p,v in pred.items():
                for g,m in masks.items():
                    aa,bb=v[m],pred['NN'][m]; n=len(aa); k=int(aa.sum())
                    assert n>0 and 0<=k<=n
                    rows.append([rep,f,a,p,g,n,k])
                    if p!='NN':
                        i,j=int((aa&~bb).sum()),int((bb&~aa).sum())
                        assert i-j==k-int(bb.sum())
                        pairs.append([rep,f,a,p,g,n,i,j,100*(i-j)/n])
    for name,data in [('results',rows),('pairs',pairs),('calibration',cal),('diagnostics',diag)]:
        oe.write(Path('experiments')/f'label_blind_shift_2026_12_12_{name}.csv',data)


if __name__=='__main__':
    main()
