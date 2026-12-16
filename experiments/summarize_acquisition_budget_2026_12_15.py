"""Summarize per-repetition synthetic rates and paired differences."""
from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path('experiments/acquisition_budget_2026_12_15')
KEY = ['condition','policy','rule','budget_per_endpoint','recovery','group']
METRICS = ['allow','unresolved','initial_allow','initial_unresolved','requests','recovered','touched']


def main():
    d = pd.read_csv(str(BASE)+'_results.csv')
    assert len(d)==19200 and not d.duplicated(['rep',*KEY]).any()
    assert (d.allow+d.deny+d.unresolved==d.n).all()
    a = d[d.group=='all']
    assert len(a)==1920 and (a.requests<=a.cap).all()
    for k in METRICS:
        d[k+'_pp'] = 100*d[k]/d.n
    s = d.groupby(KEY)[[k+'_pp' for k in METRICS]].agg(['mean','std'])
    s.columns = ['_'.join(x) for x in s.columns]
    s.to_csv(str(BASE)+'_summary.csv')
    idx = ['rep','condition','policy','budget_per_endpoint','recovery','group']
    metrics = ['allow_pp','unresolved_pp','requests_pp','touched_pp']
    x = d.pivot(index=idx,columns='rule',values=metrics)
    contrasts = []
    for rule in ('margin','width','resolution'):
        for metric in metrics:
            q = (x[(metric,rule)]-x[(metric,'random')]).rename('delta').reset_index()
            q['rule'],q['metric'] = rule,metric
            contrasts.append(q)
    ci = pd.concat(contrasts).groupby(idx[1:]+['rule','metric']).delta.agg(['mean','std','count'])
    assert (ci['count']==30).all()
    ci['mcse'] = ci['std']/np.sqrt(ci['count'])
    ci.to_csv(str(BASE)+'_contrasts.csv')
    print(f'{len(d)} records; {len(a)} policy runs; {(a.requests==a.cap).sum()} exhausted their cap')


if __name__ == '__main__':
    main()
