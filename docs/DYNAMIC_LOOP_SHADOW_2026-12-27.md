# Dynamic-loop additive shadow layer (2026-12-27)

Status: SHADOW ONLY. No live routing, no pin change, no training
dispatch, no live effect claimed. Live pin at writing: 58,224,
cycle 125. This layer observes beside the house; the house output
stays the house output.

Origin: Cory ordered a dynamic-loop version added as an additive
layer in the full house, fixing and connecting, not replacing. The
interpretation shipped here is variable recurrent depth: one shared
block repeated K times, K chosen by a learned halting signal, inside
the outer life loop. This is not a claim about any outside party's
exact architecture. It is our bounded, receipted version of the idea.

Code: `beastbox/dynamic_loop_shadow.py`, pure standard library.
Tests: `tests/test_dynamic_loop_shadow.py`.

## Math in the loop

State `h` lives in `[-1, 1]^d`. Conditioning `c` is cond62, width 62,
values in `[-1, 1]`, absent slots exact zeros with mask False.

One shared block, same weights every step:

```
f_theta(h, c) = W h + U c + b
candidate_k   = tanh(h_{k-1} + f_theta(h_{k-1}, c))
h_k           = (1 - alpha) h_{k-1} + alpha candidate_k
```

Halting, read off the state after each step:

```
p_k   = sigmoid(g(h_k)),   g(h) = w_g . h + b_g
q_k   = p_k * prod_{j<k} (1 - p_j)        halt mass at step k
E[K]  = sum_k k q_k                        expected depth
H(q)  = -sum_k q_k log q_k                 halt entropy, nats
```

`q` is a distribution: with survival `S_k = prod_{j<=k} (1 - p_j)`,
the masses telescope, `sum_{k=1..K} q_k = 1 - S_K`, and the runner
assigns the remaining mass `S_K` to the stopping step, so the
receipted distribution sums to 1 exactly. Dynamic mode stops at the
first `k >= k_min` with cumulative halt mass at or past
`halt_threshold` (default 0.99), or at the effective Kmax. Fixed mode
runs exactly `fixed_k` steps with all halt mass there, entropy 0.
Alpha-zero mode forces `alpha = 0` and is the control arm.

## Alpha zero identity, and one correction

`alpha` is zero-initialised. At `alpha = 0`:

```
h_k = (1 - 0) h_{k-1} + 0 * candidate_k = h_{k-1}
```

for every k, so `h_K = h_0` exactly. The implementation also never
rewrites the state on the alpha-zero path, so the identity holds bit
for bit, including at the bounds `h = +/-1`. The layer therefore
starts as a pure observer of the current house: same state out as in,
receipts only.

Correction recorded plainly: the literal form
`h_{k+1} = tanh(h_k + alpha f_theta(h_k, c))` is not an identity at
`alpha = 0`; it gives `tanh(h_k)`, which moves every nonzero state.
The gated residual form above keeps the same tanh candidate and makes
the zero-init claim true. Fixing, not replacing: same block, same
cond62, same house, one honest gate.

## Boundedness

`h_0` in `[-1, 1]^d` and `candidate_k = tanh(...)` in `(-1, 1)^d`.
For `alpha` in `[0, 1]`, `h_k` is a convex combination of the two,
so `h_k` stays in `[-1, 1]^d` for every k, however large the cond62
drive `U c` grows. Receipts carry `output_max_abs` and `bounded`.

## Spectral guard

The block must not amplify state without bound across depth. The
guard estimates the largest singular value `sigma_max(W)` by
deterministic power iteration on `W^T W` (fixed starts, fixed seed,
reproducible) and rejects the block before any step runs when the
estimate exceeds `spectral_limit` (default 1). Since the spectral
radius obeys `rho(W) <= sigma_max(W)`, a passed guard keeps
`rho(W) <= 1` up to the estimate. The receipt names it an estimate;
it is not dressed as an exact eigenvalue computation. Identity and
rotation blocks pass at sigma 1; a `2I` block is rejected in tests.

## Device budget

`k_max` caps depth. `device_k_budget` caps it further per device, so
a small phone runs fewer shadow steps than a desktop; the receipt
shows both `k_max` and `effective_k_max`. `latency_budget_ms`, when
set, is checked between steps and stops the loop with
`stop_reason = latency_budget`, remainder halt mass assigned to the
stopping step as usual. Receipts carry `latency_ms` measured on an
injectable clock, so tests are deterministic.

## Receipts

Every run receipts: schema `beastbox-dynamic-loop-shadow/v1`, label
SHADOW, `live_routing` / `pin_changed` / `training_dispatched` all
False, mode, alpha, `alpha_zero_identity_exact`, `k_executed`,
`k_max`, `effective_k_max`, `stop_reason`, `halt_probabilities`,
`halt_distribution` and its sum, `expected_k`, `halt_entropy_nats`,
`state_delta_l2`, `state_delta_max_abs`, input and output max abs,
the spectral block, cond62 width, present count and float32 sha256,
and latency. A rejected block raises; it never mints a success
receipt.

## A/B protocol

`run_ab_arms` runs 9 arms: modes fixed K, dynamic K, alpha zero,
crossed with cond62 correct, shuffled (deterministic rotation,
DERIVED, same value multiset, broken slot meaning), and zero. Each
arm carries its full receipt. Metrics copy, recollection, door and
nll are recorded only when the caller supplies a scorer that measures
them; without one every metric is `NOT_MEASURED`. The harness itself
measures nothing and claims no live effect.

Reading a future A/B honestly:

- Alpha zero must stay exact identity in every cond62 variant. If it
  moves, the tap is broken, not the layer learning.
- Dynamic K earns its keep only if it beats fixed K on copy,
  recollection, door or nll at equal or lower expected K, with the
  correct cond62 beating shuffled and zero. Correct tying shuffled
  means the cond62 drive is decoration.
- Halt entropy near 0 with K pinned at Kmax means the halting head
  never learned to stop; entropy high with no metric gain means it
  stops at random. Both are measurements, neither is a blocker on
  her growth; they steer the next teaching step.

## Exact remaining live step

Nothing in this change touches a live route. The next step, separate
and measured, is: tap a copy of the house state and the cond62 vector
at one serving surface behind a default-off flag, run this layer in
shadow with alpha still 0, and collect receipts against pin 58,224
until alpha-zero identity and latency on Cory's phone are proven from
receipts.

Placement proposed for that later wiring, recorded from the Dec 27
refinement discussion and not implemented here: after layer 46 and
before Hebbian memory, Trinity state carried per pass with an Omega
readout per pass, cond62 also feeding the halting head, zero-init
output projection, soft stopping mixture in training with hard stop
in inference (this shadow module already hard-stops), ponder cost on
E[K], per-pass cache, K around 4, and proof against both the current
house and a fixed-K arm at the same compute.

One gradient bound to respect in that training step: a zero output
projection initially blocks gradient into the loop and the halting
head except for the ponder penalty, so alpha (beta) must warm up from
zero, or halting must be held while the projection opens, otherwise
depth can collapse to one pass before the loop learns anything.

Only after the shadow receipts exist does a training change get
proposed: learn `alpha`, `f_theta` and `g` in the training lane with
the ponder cost and the warmup bound above, promote through the
normal board, and re-run the 9-arm A/B with a real scorer before any
live routing decision. Until those receipts exist, the honest
sentence is: shadow layer built and tested, live effect unproven.
