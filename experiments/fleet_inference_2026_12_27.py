"""Cohort-level inference for prevalence interference; synthetic research only."""
import argparse
import csv
import math
import statistics as st
import sys
from fractions import Fraction
from scipy.stats import t
from experiments import decision_loss_2026_12_25 as pilot

PREVALENCES = (Fraction(1, 20), Fraction(1, 5), Fraction(2, 5))
REF = PREVALENCES[-1]


def summarize(values):
    n = len(values)
    if n < 2:
        raise ValueError('at least two independent blocks required')
    mean, sd = st.mean(values), st.stdev(values)
    se = sd / math.sqrt(n)
    hw = float(t.ppf(.975, n-1))*se
    return n, mean, sd, se, mean-hw, mean+hw


def halfwidth(sd, n):
    return float(t.ppf(.975, n-1))*sd/math.sqrt(n)


def contrast(safe_a, unsafe_a, safe_b, unsafe_b, p, harm=10):
    """A minus B loss per 100 endpoints; negative favors A."""
    return 100*(-(1-p)*(safe_a-safe_b)+p*harm*(unsafe_a-unsafe_b))


def pilot_rows(source=None):
    pilot.validate(source)
    for p in PREVALENCES:
        ds = [100*(pilot.loss(pilot.ROWS[r,'mcar','conditional'],float(p),10,0,0)
                   -pilot.loss(pilot.ROWS[r,'mcar','marginal'],float(p),10,0,0))
              for r in range(5)]
        n, mean, sd, se, lo, hi = summarize(ds)
        need = next(k for k in range(2,100001) if halfwidth(sd,k)<=.25)
        yield str(p), n, mean, sd, se, lo, hi, halfwidth(sd,30), need


def read_fleets(path, condition):
    """Input: one safe/unsafe aggregate per block, prevalence and policy.
    Require fixed class counts, same block IDs across p and both policies.
    Caller must verify paired seeds and independence across blocks.
    """
    data = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            if row['condition'] != condition or row['mode'] not in ('conditional','marginal') or row['group'] not in ('safe','unsafe'):
                continue
            p = Fraction(row['prevalence'])
            if p not in PREVALENCES:
                continue
            key = (row['rep'],p,row['mode'],row['group'])
            n, a = int(row['n']), int(row['allow'])
            if key in data or not 0 <= a <= n or n <= 0:
                raise ValueError(f'invalid or duplicate row {key}')
            data[key] = (n,a)
    blocks = sorted({k[0] for k in data})
    if len(blocks)<2:
        raise ValueError('insufficient blocks')
    for r in blocks:
        for p in PREVALENCES:
            counts = []
            for mode in ('conditional','marginal'):
                try:
                    ns, nu = (data[r,p,mode,g][0] for g in ('safe','unsafe'))
                except KeyError as e:
                    raise ValueError(f'missing row {e}') from e
                if Fraction(nu,ns+nu)!=p:
                    raise ValueError('fleet prevalence differs from design')
                counts.append((ns,nu))
            if counts[0]!=counts[1]:
                raise ValueError('unmatched policy denominators')
    return blocks, data


def interference_rows(blocks, data):
    def delta(r, generated, target):
        rates = [Fraction(data[r,generated,m,g][1],data[r,generated,m,g][0])
                 for m in ('conditional','marginal') for g in ('safe','unsafe')]
        return float(contrast(*rates,target))
    for p in PREVALENCES:
        actual = [delta(r,p,p) for r in blocks]
        fixed = [delta(r,REF,p) for r in blocks]
        bias = [a-b for a,b in zip(actual,fixed)]
        if p==REF:
            assert all(x==0 for x in bias)
        yield str(p), st.mean(actual), st.mean(fixed), *summarize(bias)


def selftest():
    assert summarize([1.,1.,1.]) == (3,1.,0.,0.,1.,1.)
    # December 26 exact two-endpoint counterexample: high-first minus low-first.
    actual = contrast(Fraction(45,128),Fraction(53,256),Fraction(35,128),Fraction(27,256),Fraction(1,20))
    fixed = contrast(Fraction(19,64),Fraction(23,128),Fraction(21,64),Fraction(17,128),Fraction(1,20))
    assert actual == -Fraction(75,32) and fixed == Fraction(85,16)
    assert actual-fixed == -Fraction(245,32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',help='verify the archived December 24 pilot CSV')
    parser.add_argument('--fleets',help='actual prevalence-block aggregate CSV')
    parser.add_argument('--condition',default='mcar')
    args = parser.parse_args()
    selftest()
    out = csv.writer(sys.stdout,lineterminator='\n')
    if args.fleets:
        out.writerow(('p','actual_delta','fixed_delta','blocks','actual_minus_fixed','sd','mcse','ci_low','ci_high'))
        out.writerows(interference_rows(*read_fleets(args.fleets,args.condition)))
    else:
        out.writerow(('p','pilot_blocks','fixed_delta','sd','mcse','ci_low','ci_high','projected_halfwidth_30','blocks_for_halfwidth_0.25'))
        out.writerows(pilot_rows(args.source))


if __name__ == '__main__':
    main()
