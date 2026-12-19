"""Validate and summarize paired synthetic stopping experiments."""
import numpy as np
import pandas as pd

p = 'experiments/recovery_stop_2026_12_18'
d = pd.read_csv(p+'_results.csv')
keys = ['rep','condition','policy','rho','stop','group']
assert len(d)==7200 and not d.duplicated(keys).any()
assert (d.allow+d.deny+d.unresolved==d.n).all()
assert (d.spent<=d.cap).all()
old = pd.read_csv('experiments/acquisition_cost_2026_12_17_results.csv')
old = old[(old.cost_model=='hetero')&(old.rule=='aware')].copy()
old['rho'] = old.recovery.map({'independent':0.,'common':1.})
old['stop'] = 0
m = d.merge(old,on=keys,suffixes=('_new','_old'))
cols = ['n','allow','deny','unresolved','requests','recovered','touched','spent','cap']
assert len(m)==2400 and all((m[c+'_new']==m[c+'_old']).all() for c in cols)
for c in ['allow','unresolved','requests','recovered','touched','spent']:
    d[c+'_rate'] = 100*d[c]/d.n
vals = [c+'_rate' for c in ['allow','unresolved','requests','recovered','touched','spent']]
d.groupby(keys[1:])[vals].mean().to_csv(p+'_summary.csv')
w = d.pivot(index=['rep','condition','policy','rho','group'],columns='stop',values=vals)
delta = pd.DataFrame({v:w[v][1]-w[v][0] for v in vals})
z = delta.groupby(keys[1:4]+['group']).agg(['mean','std','count'])
z.columns = ['_'.join(c) for c in z.columns]
for v in vals:
    z[v+'_mcse'] = z[v+'_std']/np.sqrt(z[v+'_count'])
    assert (z[v+'_count']==30).all()
z.to_csv(p+'_contrasts.csv')
print('Validated 7200 records; matched 2400 historical records; 720 policy runs.')
