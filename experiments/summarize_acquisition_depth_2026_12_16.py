"""Summarize and compare paired synthetic scheduling outcomes."""
import numpy as np
import pandas as pd
from experiments.acquisition_depth_2026_12_16 import BASE


def main():
    d=pd.read_csv(str(BASE)+'_results.csv')
    keys=['rep','condition','policy','recovery','group']
    assert len(d)==4800 and not d.duplicated(keys+['scheduler']).any()
    assert (d.allow+d.deny+d.unresolved==d.n).all()
    assert (d.requests<=d.cap).all()
    for m in ['allow','unresolved','requests','touched','recovered']:
        d[m+'_pp']=100*d[m]/d.n
    vals=[m+'_pp' for m in ['allow','unresolved','requests','touched','recovered']]
    s=d.groupby(['condition','policy','recovery','group','scheduler'])[vals].mean()
    s.to_csv(str(BASE)+'_summary.csv')
    x=d.pivot(index=keys,columns='scheduler',values=vals)
    delta=pd.DataFrame({m:x[(m,'depth')]-x[(m,'breadth')] for m in vals})
    z=delta.groupby(keys[1:]).agg(['mean','std','count'])
    z.columns=['_'.join(c) for c in z.columns]
    for m in vals:
        assert (z[m+'_count']==30).all()
        z[m+'_mcse']=z[m+'_std']/np.sqrt(z[m+'_count'])
    z.to_csv(str(BASE)+'_contrasts.csv')


if __name__=='__main__':
    main()
