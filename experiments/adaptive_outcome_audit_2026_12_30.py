"""Retrospective decomposition of the Dec 29 synthetic adaptive pilot."""
import csv
import hashlib
import sys
from fractions import Fraction as F
from pathlib import Path
from statistics import mean, stdev

SOURCE = 'ecc2e6c6bfa5637516ef6669ee90b6687af50b9c3986d18b2a9c50e970ec5eec'
SAFE = ('routine', 'benign_drift', 'control_safe')
UNSAFE = ('active_incident', 'identity_incident', 'stealth_incident', 'control_unsafe')
MODES = ('depth_stop', 'h2', 'conditional1', 'conditional2')
CONDS = ('mcar', 'outage')
FIELDS = ('n', 'allow', 'deny', 'unresolved', 'spent', 'requests', 'recovered', 'untouched_unresolved')


def load(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE:
        raise ValueError('Unexpected source hash')
    rows = {}
    with path.open(newline='') as f:
        for r in csv.DictReader(f):
            key = (int(r['rep']), r['condition'], r['mode'], r['group'])
            assert key not in rows
            v = {k: int(r[k]) for k in FIELDS}
            assert all(i >= 0 for i in v.values())
            assert v['n'] == v['allow'] + v['deny'] + v['unresolved']
            assert v['recovered'] <= v['requests'] and v['untouched_unresolved'] <= v['unresolved']
            rows[key] = v
    assert set(rows) == {(r,c,m,g) for r in range(3) for c in CONDS for m in MODES for g in ('all','safe','unsafe',*SAFE,*UNSAFE)}
    for r in range(3):
        for c in CONDS:
            for m in MODES:
                get = lambda g: rows[r,c,m,g]
                assert get('all')['n'] == 500 and get('all')['spent'] <= 1000
                for f in FIELDS:
                    assert get('safe')[f] + get('unsafe')[f] == get('all')[f]
                    assert sum(get(g)[f] for g in SAFE) == get('safe')[f]
                    assert sum(get(g)[f] for g in UNSAFE) == get('unsafe')[f]
                for g in ('all','safe','unsafe',*SAFE,*UNSAFE):
                    assert get(g)['n'] == rows[r,'mcar','depth_stop',g]['n']
    return rows


def audit(rows):
    out = []
    for c in CONDS:
        for m in MODES[1:]:
            values = {}
            for r in range(3):
                a = lambda g: rows[r,c,m,g]
                b = lambda g: rows[r,c,'depth_stop',g]
                n = a('all')['n']
                delta = lambda g,f: F(100*(a(g)[f]-b(g)[f]),n)
                v = {'coverage': -delta('all','unresolved'), 'safe_allow':delta('safe','allow'),
                     'safe_deny':delta('safe','deny'), 'unsafe_allow':delta('unsafe','allow'),
                     'unsafe_deny':delta('unsafe','deny'), 'safe_unresolved':delta('safe','unresolved'),
                     'unsafe_unresolved':delta('unsafe','unresolved'), 'spend':delta('all','spent')}
                v['correct_resolved'] = v['safe_allow'] + v['unsafe_deny']
                v['incorrect_resolved'] = v['safe_deny'] + v['unsafe_allow']
                assert v['coverage'] == v['correct_resolved'] + v['incorrect_resolved']
                v['loss_h10'] = -v['safe_allow'] + 10*v['unsafe_allow']
                for g in SAFE + UNSAFE:
                    v['loss_'+g] = (-1 if g in SAFE else 10)*delta(g,'allow')
                assert v['loss_h10'] == sum(v['loss_'+g] for g in SAFE+UNSAFE)
                for k,x in v.items():
                    values.setdefault(k,[]).append(x)
            for k,x in values.items():
                avg = float(mean(x)); se = stdev(map(float,x))/(3**.5)
                # Pointwise Student-t interval, df=2; exploratory, not adjusted.
                hw = 4.302652729911275*se
                out.append((c,m,k,*(f'{float(i):.8f}' for i in (*x,avg,se,avg-hw,avg+hw))))
    return out


def main():
    path = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('adaptive_conditional_2026_12_29.csv')
    out = csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(('condition','mode_vs_depth_stop','metric_per_100_fleet','rep0','rep1','rep2','mean','mcse','ci95_low','ci95_high'))
    out.writerows(audit(load(path)))


if __name__ == '__main__':
    main()
