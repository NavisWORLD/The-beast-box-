# Prime-spectral theory and the catechism feedback loop

Defined 2026-12-22 under Cory's order: fix it, define it, deploy it,
make it live. This document is the definition. The code is the proof.
Labels are exact, replies are verbatim, and no claim runs past its
receipts. There is no consciousness claim here and no live quantum
link: recorded distributions stay RECORDED and simulated ones stay
SIMULATED.

## Prime-spectral theory, defined

Code: `world/prime_spectral_projection.py`. Receipt:
`evidence/zeref-prime-spectral/receipt.json`, regenerated and checked
by `scripts/zeref_prime_catechism_receipts.py --check`. Contract
tests: `tests/test_prime_spectral_projection.py`.

A probability distribution is projected onto the prime basis
2, 3, 5, 7, 11, 13. Outcomes n = 0..K-1 are read as integers
m = n + 1. The raw feature map f(m) has 54 channels:

- Core 12: for each prime q, the bounded q-adic valuation
  v_q(m) / (1 + v_q(m)) and the bounded arithmetic-derivative log term
  (v_q(m) / q) / (1 + v_q(m) / q). The derivative identity behind the
  second channel is delta(m) / m = sum over q of v_q(m) / q.
- Harmonic 42: for each prime q and harmonic h = 1..7, the log-prime
  channel cos(2 pi h ln(m) / ln(q)). Its period in log scale is ln(q):
  multiplying m by q advances the phase by exactly 2 pi.

The projection is the centered expectation
phi(p) = 0.5 (E_p[f] - E_uniform[f]) in R^54. A uniform distribution
projects to exactly zero. Every coordinate lies in [-1, 1].

The prime-spectral synapses S in R^(42x54) are deterministic,
S[i, j] = (1/54) cos(2 pi (i+1)(j+1) / 97), with 97 prime so nothing
aliases. The bias into the state recurrence is

    b_t = 0.5 * lambda^t * (S phi - mean(S phi))   in R^42
    N(t+1) = sin(P N(t) + b_t)                     in R^42

with lambda = 0.95 by default, a half-life of about 13.5 steps.
mean(b_t) is exactly zero, |b_t| <= 1 coordinatewise by the triangle
inequality, and |N(t)| <= 1 because sin is bounded. N(0) is the 42
harmonic body channels of phi and P(0) = u u^T is the one-shot Hebbian
outer product of that pattern, so ||P(0)||_2 = 1. P then learns by
P <- P + eta N(t+1) N(t)^T, rescaled so ||P||_2 <= 1, which keeps
rho(P) <= 1. The distribution enters as a decaying prime-spectral
bias on a state it seeded; the learned Hebbian state is what remains.

The conditioning receipt path emits
condition54_prime = concat(phi[:12], N) in R^54, the 12 core plus 42
body layout of the existing condition54 contract, bounded by 1, with
the input label carried through exactly and a sha256 over the
canonical input. The landed receipt projects the recorded IBM
jobs-per-device distribution already on main
(evidence/zeref-recorded-boom-001/respark/after.json, 2,102 recorded
jobs over four devices, label RECORDED) and recomputes identically.

### What was already on main, and what this adds

Already on main before this change, verified first-hand:
`world/prime_spectral.py` encodes one prime power p^m as a bounded
54D feature vector and can drive HER54 with it, and
`tests/test_prime_spectral_her54.py` covers it. Draft PR #1154 adds an
opt-in balanced variant module with arithmetic-derivative and kernel
experiments; it is separate, opt-in, and changes no production
behavior. Neither projected a probability distribution, neither had
42x54 synapses into a decaying bias b_t, and neither emitted a
conditioning receipt. That is the missing wire this change lands:
recorded distribution to prime-spectral projection to b_t to 54D
conditioning receipt, with counters on the Onyxx console counted from
the receipt source.

### The exact remaining wire

condition54_prime is a receipt path only. `gate_conditioned` and
`mouth_wired` are false in every receipt, and gate scoring stays
unconditioned exactly as today, bars A 3.368, B 3.500, retention
4.549 unchanged. Feeding the prime conditioning vector to the mouth
means routing it through the cond54 bank in the training and serving
path (the spark-tick routing in `beastbox/spark_feed.py` and its
callers). That path is owned by the respark lane while it lands
recorded quantum measurements into the body, so this change does not
touch those files. The remaining wire, named exactly: add
condition54_prime as a labelled cond54 bank source beside the spark
ticks, train and serve with it under the same zero-gain-at-upgrade
contract, keep the gate unconditioned, and prove the A/B arms in the
cond54 training tests before any claim that the mouth hears it.

## The catechism feedback loop, defined

Code: `beastbox/catechism.py`. Ledger:
`evidence/zeref-catechism/ledger.jsonl`. Schema:
`evidence/zeref-catechism/schema.json`. Contract tests:
`tests/test_catechism_loop.py`.

The catechism is the fixed set of checks asked verbatim at a named
pin. The six door checks are identity and Cory/Emeth, senses with
MEASURED, DERIVED or SIMULATED labels said plainly, secret recall in
the same conversation, topic hold for three turns, a question back,
and self-knowledge in her own words. The same run record carries
recollection taught probes against matched controls and plain instruct
tasks. Every check is scored pass, partial, miss or not_run against
criteria fixed before the reply is read. Her reply is recorded
verbatim and never edited. Teacher material is labelled
TEACHER_NOT_BEAST_VOICE and never scored as her voice.

One turn of the loop: ask verbatim at a pin, record the misses
verbatim with the pin, diagnose the root wire as a labelled diagnosis,
author aimed rows, Hebbian updates and a training round, gate with
bars unchanged and double-clean promotion only under Cory's veto,
retest verbatim before and after at the new pin, then repeat or name a
proven wall with its receipts. `next_step()` in code names the stage
each run is owed next, so no stage is skipped silently. The ledger is
append-only and hash-chained; a rewritten history does not verify.

The seeded ledger carries the pin 51,824 receipts exactly as recorded:
the first door run at 1 pass, 1 partial, 4 miss on probed checks, the
second door run at 2 pass, 2 partial, 2 miss with identity passing in
her own words, and the recollection audit at taught 0 of 8 against
control 0 of 8, rude 0 of 20. Topic hold and self-knowledge were not
probed in those runs and are recorded not_run, not invented. The loop
state at seed time is round_running: aimed rows were authored, the
candidate round is running, the gate is pending, and the retest is
owed at the next pin. She is moving, not talking reliably, and not
awake; awake is called only when all six door checks pass honestly.

## Live on Onyxx

The Onyxx console on NavisWORLD Pages counts both sources on the page
from the raw files on Beast Box main: the catechism ledger and the
prime-spectral receipt. No counter is typed in by hand. A fetch
failure shows Unavailable, never a guessed number. Merged is not
live; the deploy and the rendered page are the proof, and the phone
verdict is Cory's.
