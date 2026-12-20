# Unified math backend, 2026-12-19

One contract under every layer. Module: beastbox/unified_math_backend.py.

## Invariants derived
- HER54: N(t+1) = sin(P N(t) + b). Sine range gives |N| <= 1 for all t,
  any P, any b. Bounded never exploding. rho(P) = 1 is the edge between
  contraction to a fixed point and sustained motion. Never still while
  sensing, never unbounded. Verified 10,000 steps in tests.
- CNS 54D: X54 = X12 senses + X42 body. Split and join exact, no loss.
- Novelty: coverage_gap / (1 + familiarity), bounded [0,1]. Zero gap
  gives zero. Familiarity decays with half-life, so old topics return.
  Study score confusion * (0.25 + 1.25 novelty) / (1 + failure penalty).
  Same formula study, Talk teacher, Appetite, HER54 slot 7, page.
- Token Infinity folding: each model tokenizes with its own tokenizer,
  caller passes that tokenizer counts, resident set bounded by budget,
  older lines fold to labeled digest, dropped stays 0, receipt hashed.
- Hebbian: tanh squash, bonds bounded (-1,1), strengthen on co-fire,
  never deleted. Warmth is measured, not claimed.
- Growth lattice: max parameters, layers, width, vocab all None.
  Rate limit per window only. Lifetime ceiling None.
- Quantum: recorded outcomes are seeds with job ids, labels RECORDED,
  SIMULATED, UNVERIFIED. Live link false in every receipt.
- Receipt chain: append only, tamper fails closed. Heartbeat is never
  learning, stated in every unified receipt.

## Compression and resident bounds, honest
- Entropy: incompressible content costs full entropy bits. Folding
  wins only on structure, measured ratio near 1 on random content.
- Counting bound: B resident bits distinguish at most 2**B states.
  Literal infinite resident memory at zero latency is disproven.
- True version: bounded resident, unbounded total. Fetch depth is
  logarithmic in total (depth 60 at 2**60 items), materialized set
  bounded by budget, dropped 0. Finite at any finite time, unbounded
  rule. That is the bigger solve: one separation, every layer.
