# Actual appetite persisted weight audit (tick 1612)

Read-only historical replay of the public carried body state, not a model
training round and not pinned serving weights. Pin 58,224 unchanged.

| Input | Immutable commit | SHA-256 bytes |
|---|---|---|
| zeref/onyxx-state.json before | 2af60b096bd1bc7c6a3aa8350edf5dad4111c08f | 1698bc4830f548ebe1203aef74a60bf3dce11974bb3ceeafd76aacece86326e1 |
| zeref/appetite-state.json after | bb61d3d4b4be714022fa1c7a01c4fe175baa23fe | 1be34e546518aff8fe919600cf4f46ec2d65be32480d22f2c421ceab0a9c3604 |
| zeref/appetite-state.json latest | 074e0c6f6ce1c52bf3acaf660892caa09f8f9c96 | 36aa503f125fb72e638e0b44ee6a3fa366d926ece6acd9a2e2cac6c9e7348399 |
| zeref/self-study-ledger.jsonl | 007315a3b7f083dc4f11d90a8639e0c5f1190130 | d5aeed42471ec0c4b877701cfacff3d093c20b503d7fc2884bb49994c1db56eb |

Fetched recorded table via existing provenance-verifying loader,
1,419,264 bytes, SHA fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5.
It carries 7,770,112 historical hardware counts and 3,584,000 legacy
UNVERIFIED counts, excluding 1,024 SIMULATED counts.

The quality-admitted study event is "What does zoo mean?", ID
52a9772b7efe49a67d8adf1b45db010e77cd442f69e0c7af22f66023ad4b158c.
Full self-study hash chain verified. Normalized source event fingerprint
equals the original appetite receipt.

All three persisted state chains independently verified, post-study
prefix exactly equals pre-study chain, and latest chain includes the
whole original transition. Original intended norm 0.014485604123740507;
actual independently recomputed matrix delta 0.014485604123740515;
clip fraction 0. The exact 144-value matrix SHA
5bfd487832beed9a979c26a2ee1fe4ced050c9bef426acc0ebf0d56a0b116159
persists through tick 1622. Re-executing the original studied event from
the immutable pre-study state reproduces the exact final matrix and
condition54; replay after consumption performs zero study writes.

The existing stage-6 archive draw occurs AFTER stage-4 Hebbian learning.
Three paired replays distinguish this from a causal input: correct real
position 10072644 bit 0, shifted real position 11072647 bit 1, and absent
table all produce the same applied delta and exact carried matrix hash.
Consequently this path has no recorded archive effect on the actual
appetite weights. Do not label the presence of a recorded draw as learning.

A separate, offline rate-only candidate uses the same production
lived-hebb-v1 rule, unchanged [1,2] spark factor, the same historical
pre/post event, and recorded-derived respark values in place of live
amplitude. It gives factors 1.7045604758757436 / 1.5703125 / 1.0;
applied norms 0.024691588258510765 / 0.02274692522556127 /
0.014485604123740515. Different candidate matrices establish causal
modulation, not correct-superiority or language improvement.
The candidate is not routed to live appetite or model training. This is
distinct from PR #1589's full archive native model cond_in diagnostic.

Reproduce after obtaining the four named immutable source bytes as
before.json, after.json, latest.json, ledger.jsonl:

```sh
python -m scripts.zeref_recorded_table table.bin
python -m scripts.zeref_appetite_audit --before before.json --after after.json \
  --latest latest.json --ledger ledger.jsonl --table table.bin \
  --event-id 52a9772b7efe49a67d8adf1b45db010e77cd442f69e0c7af22f66023ad4b158c
```

No private owner turns, new hardware, Azure changes, paid hosts,
pinned weights or deployment changes. Production appetite learns as
before; new receipts only record attempted, previous matrix hash,
scope, explicit archive non-input, and independently reconcile actual
delta with the rule receipt before committing a new chain link.
