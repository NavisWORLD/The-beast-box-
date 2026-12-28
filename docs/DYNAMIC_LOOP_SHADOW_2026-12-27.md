# Dynamic-loop additive shadow layer (2026-12-27)

Status: SHADOW ONLY. No live routing, no pin change, no training
dispatch, no live effect claimed. Live pin at writing: 58,224,
cycle 125. This layer observes beside the house; the house output
stays the house output.

Origin: Cory ordered a dynamic-loop version added as an additive
layer in the full house, fixing and connecting, not replacing. The
spec shipped here is the refined placement from the Dec 27
discussion: variable recurrent depth, one shared block, learned
halting, inside the outer life loop. It is not a claim about any
outside party's exact architecture.

Code: `beastbox/dynamic_loop_shadow.py`, pure standard library.
Tests: `tests/test_dynamic_loop_shadow.py`.

## Exact placement

After layer 46, before Hebbian memory. Hebbian memory applies after
the loop, once per token, never per pass, so depth cannot multiply
Hebbian writes. The loop carries its own Trinity state `s`; the outer
HER54 identity is never written by this layer, and every receipt
states `outer_her54_identity_written: false`. HER54, cond62, memory
and identity are connected to, not replaced.

## Math in the loop

State `h` in `[-1, 1]^d`, Trinity state `s` exactly 54D, Omega
readout per pass, conditioning `c` is cond62 (width 62, absent slots
exact zeros with mask False). One shared block `L`, same weights every
pass. Start `K = 4`.

```
h_k, s_k, Omega_k = L(h_{k-1} + A h_0 + e_k, s_{k-1})
lambda_k = sigmoid(w^T [norm(h_k); s_k; Omega_k; c] + b)
p_k      = lambda_k * prod_{j<k} (1 - lambda_j)
```

`A` is a learned input projection, `e_k` a per-pass embedding, both
small or zero at init (`zero_weights` starts them exactly zero).
`norm` is RMS norm. The last pass takes the remainder mass, so with
survival `S_k = prod_{j<=k} (1 - lambda_j)` the masses telescope and
the receipted `k_distribution` sums to 1 exactly.

```
training:   h_out = h_0 + W_o sum_k p_k (h_k - h_0)   soft mixture
inference:  hard stop when cumulative p reaches threshold,
            h_out = h_0 + W_o (h_K - h_0)              selected pass
loss        = LM loss + beta * E[K],   E[K] = sum_k k p_k
H(p)        = -sum_k p_k log p_k       halt entropy, nats
```

`s_out` and `Omega_out` are defined the same way as `h_out`: soft
weighted sum `sum_k p_k s_k` in training, selected pass in hard
inference. No third definition hides anywhere.

## W_o zero identity, and the gradient correction

`W_o` is zero-initialised, so `h_out = h_0` exactly, the current
checkpoint bit for bit, whatever the loop and halting head do. Tests
prove the output is independent of loop drive and halting bias while
`W_o` is zero.

Correction recorded plainly: that same zero blocks gradient into the
loop and halting head through the output, while the ponder term
`beta * E[K]` still pushes halting earlier. The derivative is exact:

```
E[K] = 1 + sum_{k=2..K} prod_{j<k} (1 - lambda_j)
d E[K] / d lambda_m <= 0   for every m
```

so ponder pressure alone collapses depth toward one pass before the
loop learns anything. Two guards ship with the layer: `beta_at`
warms beta linearly from exactly 0, and `halting_prior_lambda` can
hold lambda at a fixed prior while `W_o` opens. Training must use at
least one; the receipt records which. `ponder_gradient_wrt_lambda`
is tested against numeric differentiation.

An earlier draft of this layer used a gated residual alpha form
because the literal `tanh(h_k + alpha f)` is not an identity at
`alpha = 0`. The `W_o` form here supersedes it and keeps the same
exact-identity property at the output projection, which is where the
refined spec puts it.

## Boundedness and spectral guard

`h`, `s` and Omega updates pass through tanh, so each stays in
`[-1, 1]` componentwise at every pass. The guard estimates
`sigma_max` of the state matrix of `L` by deterministic power
iteration on `W^T W` and rejects the block before any pass runs when
the estimate exceeds the limit (default 1). Since
`rho(W) <= sigma_max(W)`, a passed guard keeps `rho(W) <= 1` up to
the estimate, labelled an estimate in receipts. Identity and rotation
pass; a `2I` block is rejected in tests.

## Per-pass cache

Each pass caches per-token keys (the pass state) and Trinity state. A
token that hard-stops early carries its last keys and state forward
into later pass snapshots instead of recomputing.
`run_token_batch_shadow` receipts per-pass active and carried token
counts, total cache entries, and a float64 byte estimate. Device
budget: `device_k_budget` caps K per device under `k_max`;
`latency_budget_ms` is checked between passes in inference and stops
with `stop_reason = latency_budget`, remainder mass assigned to the
stopping pass. Latency is measured on an injectable clock.

## Soft train, hard inference mismatch

The mixture the loss sees is not the selected pass inference runs.
`compare_soft_hard` measures that gap on identical weights and inputs:
output delta, Trinity delta, soft expected passes, hard K. It is a
receipted number to watch during training, not an assumed zero. If
the mismatch stays large while heldout loss improves, the improvement
is not yet an inference improvement.

## Receipts

Every run receipts: schema `beastbox-dynamic-loop-shadow/v2`, label
SHADOW, `live_routing` / `pin_changed` / `training_dispatched` all
False, placement (after layer 46, before Hebbian memory, Hebbian once
per token after the loop, HER54 identity not written), mode, phase,
parameter count, `w_out_zero` and identity exactness, `k_executed`,
`k_max`, effective Kmax, `stop_reason`, selected pass,
`halting_lambdas`, halting prior, `k_distribution` and its sum,
expected passes, halt entropy, beta and ponder loss, state delta,
spectral block, cond62 width, present count, float32 sha256 and
`feeds_halting`, cache entries and byte estimate, and latency. A
rejected block raises; it never mints a success receipt.

## A/B proof protocol

`run_ab_arms` runs 12 arms: current (`W_o` zero), fixed K, adaptive
K, and a parameter-matched ordinary-layer control (same weights
applied once, so parameter count matches by construction; only pass
count differs), crossed with cond62 correct, shuffled (deterministic
rotation, DERIVED, same value multiset, broken slot meaning) and
zero. The shuffled and zero arms are also the cond62 halting
ablation, since cond62 feeds the halting head; tests prove lambda
moves under both.

Copy, recollection, door and nll are recorded only from a caller
scorer; without one every metric is `NOT_MEASURED`. With nll
measured, the harness derives nll per expected pass.

The proof that counts, when training exists: current versus fixed K
at the same compute versus adaptive, heldout loss per compute. Fixed
K is set to the adaptive expected passes rounded on validation, never
chosen on heldout. Adaptive earns its keep only if it beats both
current and fixed-K same-compute on heldout loss per compute, with
correct cond62 beating shuffled and zero, and copy, recollection and
door not regressing. Correct tying shuffled means the cond62 halting
input is decoration. Halt entropy near 0 with K pinned at Kmax means
halting never learned to stop; both are measurements that steer
teaching, never blockers on her growth.

## Exact remaining live step

Nothing in this change touches a live route. Next, separate and
measured: tap house state, Trinity state and cond62 after layer 46
at one serving surface behind a default-off flag, `W_o` still zero,
collect shadow receipts against pin 58,224 until identity, K
distribution and phone latency are proven from receipts. Only then
propose training `W_o`, `L`, `A`, `e_k` and the halting head with
beta warmup from 0 and the halting prior held while `W_o` opens,
promote through the normal board, and run the 12-arm A/B with a real
scorer on heldout loss per compute before any live routing decision.
Until those receipts exist, the honest sentence is: shadow layer
built and tested, live effect unproven.
