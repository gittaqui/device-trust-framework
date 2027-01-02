"""Restricted synthetic scheduler timing pilot; not a security efficacy test."""
import csv
import hashlib
import random
import resource
import subprocess
import sys
import time

import numpy as np
from experiments import adaptive_conditional_2026_12_29 as ac

ROOT = 2027010101
SIZES = (100, 500, 2000)
CONDITIONS = ('mcar', 'outage')
MODES = (1, 2)
REPS = 3
FIELDS = ('n', 'condition', 'rep', 'horizon', 'seconds', 'peak_rss_kib',
          'initial_unresolved', 'final_unresolved', 'requests', 'spent',
          'rank_calls', 'fixture_sha256', 'output_sha256')


def fixture(n, rep, condition):
    rng = np.random.default_rng(np.random.SeedSequence([ROOT, n, rep]))
    def sample(k):
        z = .55*rng.standard_normal((k, 1)) + .85*rng.standard_normal((k, 8))
        return 1/(1+np.exp(-z))
    train, x = sample(5000), sample(n)
    w = np.array([.19, .17, .16, .14, .12, .09, .08, .05])
    mask = rng.random(x.shape) < .3
    u, mix = rng.random(x.shape), rng.random((n, 1))
    success = np.where(mix < .5, u[:, :1], u) < .5
    if condition == 'outage':
        mask = np.broadcast_to(np.isin(np.arange(8), [0, 1, 2]), x.shape)
    return train, x, w, mask, success


def digest(*arrays):
    return hashlib.sha256(b''.join(np.ascontiguousarray(a).tobytes() for a in arrays)).hexdigest()


def worker(n, condition, rep, horizon):
    train, x, w, mask, success = fixture(n, rep, condition)
    initial = ac.ab.decision(*ac.ab.bounds(np.where(mask, np.nan, x), w, 0), .5)
    count = 0
    original = ac.ConditionalRanker.rank
    def counted(self, *args, **kwargs):
        nonlocal count
        count += 1
        return original(self, *args, **kwargs)
    ac.ConditionalRanker.rank = counted
    try:
        start = time.perf_counter()
        d, req, got = ac.acquire(x, mask, w, .5, success, 2*n, train, horizon)
        elapsed = time.perf_counter()-start
    finally:
        ac.ConditionalRanker.rank = original
    assert np.count_nonzero(d == 0) <= np.count_nonzero(initial == 0)
    assert int((req*ac.COST).sum()) <= 2*n
    return (n, condition, rep, horizon, f'{elapsed:.9f}', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            int((initial == 0).sum()), int((d == 0).sum()), int(req.sum()),
            int((req*ac.COST).sum()), count, digest(train,x,w,mask,success), digest(d,req,got))


def main():
    if len(sys.argv) == 6 and sys.argv[1] == '--worker':
        n, condition, rep, horizon = sys.argv[2:]
        csv.writer(sys.stdout, lineterminator='\n').writerow(worker(int(n),condition,int(rep),int(horizon)))
        return
    jobs = [(n,c,r,h) for n in SIZES for c in CONDITIONS for r in range(REPS) for h in MODES]
    random.Random(ROOT).shuffle(jobs)
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(FIELDS)
    for job in jobs:
        line = subprocess.check_output([sys.executable, '-m', __spec__.name, '--worker', *map(str,job)], text=True)
        sys.stdout.write(line)
        sys.stdout.flush()


if __name__ == '__main__':
    main()
