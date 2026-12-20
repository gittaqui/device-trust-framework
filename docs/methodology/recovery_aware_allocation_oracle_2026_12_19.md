# Recovery-aware acquisition: exact two-endpoint scheduling oracle
Date: 2026-12-19 | Status: analytical result and prospective experimental protocol, not a deployed policy

## Motivation and scope
December 16 showed that concentrated acquisition can improve coverage under correlated missingness, but not uniformly. December 17 introduced heterogeneous costs; December 18 isolated first-failure stopping within breadth-first acquisition. That last ablation cannot address an outage in which the first round consumes the budget. This note gives a tractable oracle that combines recovery history with cross-endpoint allocation and defines a falsifiable follow-up. It does not change the existing classifier or production access controls.

## Recovery posterior for arbitrary histories
Use exactly the December 18 mixture: with probability rho an endpoint's potential recoveries are all equal to one common Bernoulli(1/2) variable; otherwise distinct features have independent Bernoulli(1/2) recoveries. Mixture membership and telemetry values are independent. Different endpoints are independent. Each feature is requested at most once. Let s and f be the numbers of successes and failures observed so far, and define unnormalized posterior component weights

    I = (1-rho) * 2^(-(s+f))
    C_plus = (rho/2) * indicator(f == 0)
    C_minus = (rho/2) * indicator(s == 0)

Then the predictive probability of a distinct next feature succeeding is

    q(s,f;rho) = (I/2 + C_plus)/(I+C_plus+C_minus).

This follows by multiplying each component's prior by the likelihood of the observed ordered history. Adaptive selection does not alter the calculation if selection depends only on observed history and does not reveal unattempted recovery outcomes. At rho=1 a mixed history has probability zero; a numerical implementation must reject that state or use a separately justified model, not divide by zero. The posterior is a recovery probability, not a probability that a device is safe. The previous all-fail formula is the special case s=0, f>0. After one success q=(1+rho)/2, after one failure q=(1-rho)/2; mixed histories give q=1/2 when rho<1. In deployment rho and the mixture assumptions are unknown.

## Exact finite-horizon allocation example
There are two initially unresolved endpoints A and B, each with two independent fair binary safety-oriented features, independent of recoveries. Each endpoint score is T=(x1+x2)/2; ALLOW if T>=3/4, DENY if T<3/4, with the December 13 interval rule when features are absent. Thus either one observed zero or two observed ones resolves the decision. Both endpoints start entirely missing. An attempt costs one unit; the shared hard budget is exactly two units. A failed request leaves its feature missing and cannot be repeated. The utility is the number of endpoints with resolved decisions (either ALLOW or DENY); no latent security label or error cost is supplied. All policies use the same first request (A1, without loss of generality by symmetry).

The first request succeeds and observes zero with probability 1/4, succeeds and observes one with probability 1/4, and fails with probability 1/2. Immediate resolution probability for a first request on untouched B is 1/4. After observing A1=1, requesting A2 resolves A whenever recovery succeeds, with conditional probability (1+rho)/2. After failure of A1, requesting A2 resolves A only on successful recovery of a zero, with probability (1-rho)/4.

Hence with one remaining unit the optimal allocation is:
- A1=0 observed: request B1 (A is already resolved).
- A1=1 observed: request A2 (conditional resolution probability at least 1/2 exceeds 1/4).
- A1 failed: request B1 (weakly better than A2, strictly better when rho>0).

The endpoint-symmetric first step and exhaustive remaining actions establish finite-horizon optimality for this particular objective and toy model, not a general optimality claim.

Compare three policies: breadth (always request B1 next); depth (request A2 whenever A remains unresolved); history-aware hybrid (use the optimal rule above). By conditioning on the first outcome,

    E[breadth] = 1/2
    E[depth] = 1/4 + (1/4)(1/4) + (1/4)(1+rho)/2 + (1/2)(1-rho)/4 = 9/16
    E[hybrid] = 1/4 + (3/4)(1/4) + (1/4)(1+rho)/2 = 9/16 + rho/8.

The hybrid therefore weakly improves on depth for all rho in [0,1], and strictly improves for rho>0, at the same two attempts. At rho=1 the expected resolved count is 11/16 versus 9/16 (depth) and 1/2 (breadth). Dividing by two gives the fraction of endpoints resolved; the hybrid gains 6.25 percentage points over depth and 9.375 points over breadth at rho=1. These are exact theoretical expectations under hypothetical assumptions, not observed enterprise coverage. More resolved decisions do not imply more correct or safer decisions.

| rho | breadth | depth | hybrid |
|---:|---:|---:|---:|
| 0 | 1/2 | 9/16 | 9/16 |
| 1/4 | 1/2 | 9/16 | 19/32 |
| 1/2 | 1/2 | 9/16 | 5/8 |
| 3/4 | 1/2 | 9/16 | 21/32 |
| 1 | 1/2 | 9/16 | 11/16 |

## Independent arithmetic verification
On 2026-12-19 the following standard-library calculation was executed; all five assertions on normalized mass and the three analytical expectations passed. The calculation enumerates 16 telemetry vectors times 16 potential recovery vectors at each rho (256 worlds, including zero-mass worlds), not a Monte Carlo simulation. The acquisition policy only sees revealed values and whether requests succeeded.

```python
from fractions import Fraction as F
from itertools import product
for rho in map(F, ['0', '1/4', '1/2', '3/4', '1']):
    def pr(r):
        return (1-rho)/4 + (rho/2 if r[0] == r[1] else 0)
    totals = {k: F(0) for k in ['breadth', 'depth', 'hybrid']}
    mass = F(0)
    for x in product([0,1], repeat=4):
        for r in product([0,1], repeat=4):
            p = pr(r[:2])*pr(r[2:])/16
            mass += p
            for mode in totals:
                obs = [None]*4
                if r[0]:
                    obs[0] = x[0]
                def resolved(a):
                    return 0 in a or all(v == 1 for v in a)
                j = 2 if (mode == 'breadth' or resolved(obs[:2])
                          or (mode == 'hybrid' and obs[0] is None)) else 1
                if r[j]:
                    obs[j] = x[j]
                totals[mode] += p*(int(resolved(obs[:2]))
                                  + int(resolved(obs[2:])))
    assert mass == 1
    assert totals == {'breadth': F(1,2), 'depth': F(9,16),
                      'hybrid': F(9,16)+rho/8}
    print(rho, totals)
```

## Prospective full-benchmark protocol (not executed)
Keep the existing eight-feature, F0.03 and LR frozen policies, interval rule, and cost vector [1,2,3,1,2,1,4,3]. Compare cost-aware breadth/no-stop, breadth/first-failure, concentrated/no-stop, concentrated/first-failure, and history-aware global scheduling; include a no-acquisition arm. Use the December 18 generator and frozen historical calibration for a paired reproduction block; reserve new independent cohorts for a distinct evaluation block. Do not tune on evaluation outcomes. At each acquisition, a candidate priority can use q(s,f;rho_hat) times expected one-step resolution gain divided by cost, but complementary features can have zero one-step resolution probability. Include a two-step lookahead ablation using a training-only model of feature completions. Never label uniform completion heuristics as calibrated posterior distributions. Recompute priorities after observed acquisitions; compare with the existing batched rankers. Charge failures, prohibit retries, skip unaffordable candidates, enforce cap, and leave unresolved decisions non-ALLOW. Use rho_hat=0, 0.5, 1 for a fixed-prior misspecification sensitivity and a separately labeled known-rho simulation oracle; a deployment claim would require training/validation on recovery histories.

Prespecify MCAR 30% and three-feature correlated outage, rho in {0,0.5,1}, costs as above and caps 100,200,400 cost units per 100 endpoints. Use 30 fresh paired cohorts of 5,000 rows each, independent of the December 15-18 cohorts, alongside a reproduction block; record seeds before execution. Hold labels and potential recoveries fixed across policies in a cohort; selection must not see latent labels or unobserved recoveries. Primary contrast: history-aware versus concentrated first-failure, at rho=0.5, outage, cap=200, on overall unresolved fraction. Report legitimate ALLOW and unsafe ALLOW as co-reported safety/availability endpoints, not claims of superiority if only coverage improves. Additional metrics: actual spend, resolved decisions per cost unit, failed acquisitions, intervention count, untouched unresolved fraction by scenario, and request count distribution. Report paired cohort-level differences and Monte Carlo standard errors, with descriptive secondary contrasts and explicit denominators. Distinguish equal budget caps from equal actual expenditure; report both and do not force wasteful requests. Test invariance to hidden values/recoveries before revelation, exhaustive toy oracle equivalence, no duplicate requests, monotonic expenditure, consistent resolved decisions under accurate recovered evidence, and prior edge cases. A production-grade implementation requires latency and independent telemetry validation; this protocol is exploratory and not a registered confirmatory study.

## Related work and novelty boundary
S. Ji and L. Carin, "Cost-sensitive feature acquisition and classification," Pattern Recognition, 40(5), 1474-1485, May 2007, doi:10.1016/j.patcog.2006.11.008. Verified 2026-12-19 against the Duke institutional publication record (https://scholars.duke.edu/publication/703225) and DBLP author index (https://dblp.org/pid/35/4137.html); Duke supplies DOI and pages. Only abstract and metadata reviewed. Their partially observable decision-process formulation and adaptive stopping establish sequential costly sensing as prior art. The small oracle here illustrates recovery dependence, cross-endpoint budget allocation and interval resolution; neither Bayesian updating nor cost-aware sequential acquisition is claimed novel. An actual scientific contribution must be demonstrated in the enterprise-specific security/availability trade-off, with independent validation.
