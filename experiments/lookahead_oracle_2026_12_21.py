"""Finite-model receding-horizon benchmark; synthetic assumptions, research only."""
from functools import lru_cache
from itertools import product
import csv
import sys


def problem(weights, costs, threshold):
    n = len(weights)
    initial = 'U' * (2*n)

    def decisions(state):
        result = []
        for e in range(2):
            v = state[e*n:(e+1)*n]
            lo = sum(w for w, x in zip(weights, v) if x == '1')
            hi = sum(w for w, x in zip(weights, v) if x != '0')
            result.append(1 if lo >= threshold else -1 if hi < threshold else 0)
        return result

    def coverage(state):
        return sum(d != 0 for d in decisions(state))

    def candidates(state, budget):
        d = decisions(state)
        return [j for j, v in enumerate(state)
                if v == 'U' and not d[j//n] and costs[j%n] <= budget]

    def branches(state, j, rho):
        v = state[j//n*n:(j//n+1)*n]
        s, f = v.count('0') + v.count('1'), v.count('F')
        i = (1-rho)*2**(-s-f)
        plus, minus = rho/2*(f == 0), rho/2*(s == 0)
        assert i+plus+minus > 0
        q = (i/2+plus)/(i+plus+minus)
        return [(state[:j]+x+state[j+1:], p)
                for x, p in [('F', 1-q), ('0', q/2), ('1', q/2)] if p]

    def planner(rho, horizon):
        @lru_cache(None)
        def solve(state, budget, depth):
            best = coverage(state), -1
            if depth:
                for j in candidates(state, budget):
                    value = sum(p*solve(z, budget-costs[j%n], depth-1)[0]
                                for z, p in branches(state, j, rho))
                    if value > best[0]+1e-12:
                        best = value, j
            return best
        return lambda state, budget: solve(state, budget, horizon)

    def greedy(rho):
        def choose(state, budget):
            best = (-1, -1, 0)
            for j in candidates(state, budget):
                outcomes = branches(state, j, rho)
                gain = sum(p*(coverage(z)-coverage(state)) for z, p in outcomes)
                q = sum(p for z, p in outcomes if z[j] != 'F')
                key = (gain/costs[j%n], q*weights[j%n]/costs[j%n], -j)
                if key > best:
                    best = key
            return -best[2] if best[0] >= 0 else -1
        return choose

    def expectation(policy, budget, rho):
        @lru_cache(None)
        def go(state, b):
            j = policy(state, b)
            if j == -1:
                return coverage(state), 0, decisions(state).count(1)
            assert j in candidates(state, b)
            v = [0., costs[j%n], 0.]
            for z, p in branches(state, j, rho):
                for k, a in enumerate(go(z, b-costs[j%n])):
                    v[k] += p*a
            return tuple(v)
        return go(initial, budget)

    def enumerate_worlds(policy, budget, rho):
        bits = list(product((0, 1), repeat=2*n))
        def mass(v):
            return (1-rho)/2**n + rho/2*(len(set(v)) == 1)
        total, norm = [0., 0., 0.], 0.
        for x in bits:
            for rec in bits:
                p = mass(rec[:n])*mass(rec[n:])/len(bits)
                if not p:
                    continue
                norm += p
                state, b = initial, budget
                while (j := policy(state, b)) != -1:
                    assert j in candidates(state, b)
                    state = state[:j]+(str(x[j]) if rec[j] else 'F')+state[j+1:]
                    b -= costs[j%n]
                for e, d in enumerate(decisions(state)):
                    actual = sum(w*v for w, v in zip(weights, x[e*n:(e+1)*n]))
                    assert not d or d == (1 if actual >= threshold else -1)
                for k, v in enumerate((coverage(state), budget-b, decisions(state).count(1))):
                    total[k] += p*v
        assert abs(norm-1) < 1e-10
        return tuple(total)
    return initial, planner, greedy, expectation, enumerate_worlds


def main():
    old, plan, _, _, worlds = problem((1, 1), (1, 1), 2)
    for rho in (0, .25, .5, .75, 1):
        p = plan(rho, 4)
        assert abs(p(old, 2)[0] - (9/16+rho/8)) < 1e-10
        assert abs(worlds(lambda s,b: p(s,b)[1], 2, rho)[0] - (9/16+rho/8)) < 1e-10
    initial, plan, greedy, expect, worlds = problem((1,1,2), (1,2,3), 3)
    historical = ((.125,.1796875,.3125), (.125,.23828125,.37255859375), (.125,.296875,.4296875))
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(('rho','budget','policy','coverage','spend','allow','deny','regret'))
    for i, rho in enumerate((0,.5,1)):
        for k, budget in enumerate((3,5,7)):
            full = plan(rho, 6)
            upper = full(initial,budget)[0]/2
            assert abs(upper-historical[i][k]) < 1e-10
            policies = {'greedy': greedy(rho)}
            for h in (1,2,3,6):
                p = plan(rho,h)
                policies[f'h{h}' if h != 6 else 'full'] = lambda s,b,p=p: p(s,b)[1]
            for name, policy in policies.items():
                a = expect(policy,budget,rho)
                b = worlds(policy,budget,rho)
                assert all(abs(x-y)<1e-10 for x,y in zip(a,b))
                assert a[0]/2 <= upper+1e-10 and 0 <= a[1] <= budget
                out.writerow((rho,budget,name,a[0]/2,a[1],a[2]/2,(a[0]-a[2])/2,upper-a[0]/2))


if __name__ == '__main__':
    main()
