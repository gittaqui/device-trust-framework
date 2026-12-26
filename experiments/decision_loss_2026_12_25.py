"""Retrospective synthetic sensitivity analysis; never modifies enforcement.
Frozen safe/unsafe aggregates from first_round_completion_2026_12_24.csv.
Use --source PATH to verify the snapshot against the original 300-row CSV.
"""
import argparse
import csv
import hashlib
import itertools
import statistics as st
import sys
from pathlib import Path

SOURCE_SHA = '7c4c8d9d8930ecab2d9f08f8ffcaaa4a1b0eaea43d50c60b5a7ea2925371a12a'
# rep, condition, mode, then (n, allow, unresolved, spent) for safe and unsafe
DATA = '''0,mcar,marginal,2890,1254,1416,3524,2110,279,875,1476
0,mcar,joint,2890,1250,1418,3518,2110,283,873,1482
0,mcar,conditional,2890,1233,1435,3433,2110,276,853,1567
0,outage,marginal,2890,0,2887,2841,2110,0,2063,2157
0,outage,joint,2890,0,2877,2553,2110,0,2019,2445
0,outage,conditional,2890,0,2880,2349,2110,0,2018,2649
1,mcar,marginal,2941,1190,1509,3515,2059,305,825,1485
1,mcar,joint,2941,1190,1508,3543,2059,304,829,1457
1,mcar,conditional,2941,1177,1523,3433,2059,295,821,1567
1,outage,marginal,2941,0,2925,2709,2059,0,1937,2289
1,outage,joint,2941,0,2926,2754,2059,0,1958,2244
1,outage,conditional,2941,0,2924,2406,2059,0,1929,2592
2,mcar,marginal,2911,1217,1478,3481,2089,276,898,1519
2,mcar,joint,2911,1221,1475,3492,2089,275,897,1508
2,mcar,conditional,2911,1217,1481,3354,2089,272,879,1646
2,outage,marginal,2911,0,2897,2913,2089,0,2011,2085
2,outage,joint,2911,0,2896,2637,2089,0,1993,2361
2,outage,conditional,2911,0,2897,2367,2089,0,1990,2632
3,mcar,marginal,2956,1263,1469,3400,2044,264,869,1600
3,mcar,joint,2956,1269,1465,3425,2044,269,862,1575
3,mcar,conditional,2956,1259,1471,3359,2044,260,855,1641
3,outage,marginal,2956,0,2944,2880,2044,0,1967,2118
3,outage,joint,2956,0,2944,2841,2044,0,1960,2157
3,outage,conditional,2956,0,2945,2628,2044,0,1953,2370
4,mcar,marginal,2922,1238,1445,3485,2078,283,844,1515
4,mcar,joint,2922,1236,1446,3486,2078,285,842,1514
4,mcar,conditional,2922,1219,1461,3375,2078,283,817,1625
4,outage,marginal,2922,0,2920,2703,2078,0,1987,2295
4,outage,joint,2922,0,2906,2682,2078,0,1925,2316
4,outage,conditional,2922,0,2907,2367,2078,0,1920,2631'''
MODES = ('marginal', 'joint', 'conditional')
CONDS = ('mcar', 'outage')
ROWS = {(int(r), c, m): tuple(map(int, v))
        for r, c, m, *v in csv.reader(DATA.splitlines())}


def validate(source=None):
    assert set(ROWS) == set(itertools.product(range(5), CONDS, MODES))
    for r, c, m in ROWS:
        ns, a, u, k, nu, b, v, l = ROWS[r, c, m]
        assert ns + nu == 5000 and min(ns, nu) > 0
        assert 0 <= a + u <= ns and 0 <= b + v <= nu
        assert min(a, u, k, b, v, l) >= 0 and k + l <= 5000
        assert (ns, nu) == (ROWS[r, c, 'marginal'][0], ROWS[r, c, 'marginal'][4])
    if source is not None:
        assert hashlib.sha256(Path(source).read_bytes()).hexdigest() == SOURCE_SHA
        with open(source, newline='') as f:
            original = list(csv.DictReader(f))
        assert len(original) == 300
        ix = {(int(x['rep']), x['condition'], x['mode'], x['group']): x for x in original}
        assert len(ix) == 300
        for key, val in ROWS.items():
            assert val == tuple(int(ix[(*key, g)][field]) for g in ('safe', 'unsafe')
                                for field in ('n', 'allow', 'unresolved', 'spent'))


def loss(row, prevalence, harm, delay, price):
    """Loss in units of one legitimate blocked access, per endpoint."""
    ns, a, u, k, nu, b, v, l = row
    p = nu/(ns+nu) if prevalence == 'observed' else prevalence
    safe = 1-a/ns + delay*u/ns + price*k/ns
    unsafe = harm*b/nu + delay*v/nu + price*l/nu
    return (1-p)*safe + p*unsafe


def critical_harm(condition, prevalence):
    """Conditional vs marginal, zero delay and price; None if no ALLOW difference."""
    da, db = [], []
    for rep in range(5):
        s,a,_,_,u,b,_,_ = ROWS[rep,condition,'conditional']
        _,x,_,_,_,y,_,_ = ROWS[rep,condition,'marginal']
        da.append((a-x)/s); db.append((b-y)/u)
    return None if st.mean(db) == 0 else (1-prevalence)*st.mean(da)/(prevalence*st.mean(db))


def selftest():
    # At observed mixture, equivalent to direct population loss counts.
    for row in ROWS.values():
        ns,a,u,k,nu,b,v,l = row
        expected = (ns-a+10*b+.5*(u+v)+.05*(k+l))/(ns+nu)
        assert abs(loss(row,'observed',10,.5,.05)-expected) < 1e-12
    for p in (.01,.05,.2,.4):
        h = critical_harm('mcar',p)
        assert h > 0
        assert abs(st.mean(loss(ROWS[r,'mcar','conditional'],p,h,0,0)-
                           loss(ROWS[r,'mcar','marginal'],p,h,0,0) for r in range(5))) < 1e-12
    assert critical_harm('outage',.2) is None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--source'); args = ap.parse_args()
    validate(args.source); selftest()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(('condition','prevalence','harm','delay','price','mode','mean_loss',
                  'delta_vs_marginal','paired_mcse','reps_lower_loss','lowest_mean_loss'))
    for c,p,h,d,k in itertools.product(CONDS,(.01,.05,.2,.4,'observed'),(1,10,100),(0,.1,.5),(0,.05)):
        values = {m:[loss(ROWS[r,c,m],p,h,d,k) for r in range(5)] for m in MODES}
        means = {m:st.mean(v) for m,v in values.items()}
        best = min(means.values())
        for m in MODES:
            diff = [a-b for a,b in zip(values[m],values['marginal'])]
            out.writerow((c,p,h,d,k,m,f'{means[m]:.10f}',f'{st.mean(diff):.10f}',
                          f'{st.stdev(diff)/5**.5:.10f}',sum(x < -1e-12 for x in diff),
                          int(abs(means[m]-best)<1e-12)))


if __name__ == '__main__':
    main()
