# C129 native last1 versus last2 capacity diagnostic

Exact native pin59,504 isolated copy, no architecture replacement. This
follows repeated failure of restrictive last-block projection and replay
under a .25-initial-L2 per-block cap. In a distinct capacity ablation, only
the existing last one or last two blocks are trainable. The latter includes
native penultimate HER54 state transition and final block; other 44 or 45
blocks, Hebbian, decoder and identity weights frozen. Complete model parameter
hash restored, disk checkpoint unchanged, no synthetic live knowledge.

Locked new dev60061/test60067, each 8 randomized taught/control pairs and
16 unrelated wash labels; exact distinct64 target tokens and names, 160
previous last-block/adaptive/intersection tokens excluded, no target token
in any prompt, distinct templates. Explicit taught support exposure only;
controls and both heldout query forms are never optimized. No dev query
generation. For each depth shared256 acquisition steps at .25 initial block
L2 per-block cap, then compare .25 versus .50 per-block cap (absolute20)
on same 160 unrelated steps plus fixed .25-weight support replay, using
only seen TRAIN full teacher-forced support/wash utility to select. If
neither qualifies both >=13/16, no test. Both qualified.

| Dev depth/cap | Old TRAIN full exact | New TRAIN full exact |
|---|---:|---:|
| Last1 .25 | 13/16 | 15/16 |
| Last1 .50 | 16/16 | 16/16 |
| Last2 .25 | 16/16 | 16/16 |
| Last2 .50 | 16/16 | 16/16 |

Both .50 selected. Last2 .25 also exact both; .50 wins by a very small
maximum-train-CE tie-break, not a robust demonstrated preference before test.
No Fisher penalty was tested in this finite replay-alone ablation.

## Untouched test actual native complete generation

The exact pin baseline old heldout0/16. Both depths train with same256
explicit support updates, then320 unrelated updates with fixed replay.
Score every reply verbatim with teacher, retrieval, history, senses and
context-memory off.

| Test metric | Last1 | Last2 |
|---|---:|---:|
| Immediate original taught | 8/8 | 8/8 |
| Immediate heldout taught | 16/16 | 16/16 |
| Delayed original taught at320 | 8/8 | 8/8 |
| Delayed old heldout at320 | 16/16 | 16/16 |
| Delayed new wash heldout at320 | 32/32 | 30/32 |
| Delayed old controls | 0/16 | 0/16 |
| Delayed old identity-paired p | .0078125 | .0078125 |
| Delayed heldout old NLL | .012667 | .035279 |
| Delayed heldout new NLL | .524770 | .427356 |
| Delayed control old-label intrusion | 4/16 | 9/16 |
| Delayed control new-label intrusion | 12/16 | 7/16 |
| Delayed control strict abstention | 0/16 | 0/16 |

All exact native old-label retention and new-label transfer succeeded in
last1 on this particular narrow synthetic task. Last2 did not increase
exact acquisition or retention, and new transfer fell slightly. This is
the fourth separate immediate form-transfer panel to achieve16/16, and the
first bounded recipe here preserving all old and new exact after320 unrelated
updates with continued support replay. It does not establish passive forgetting
resistance or unknown-identity abstention. Control wrong-label intrusions
remain universal.

## Ordinary-language preservation measured, not solved

Official existing public English clarity heldout corpus (64 passages,
64 predicted tokens each, 4,096 total; public books/dialogue, source hash
in summary). Same no-context next-token NLL method, not claiming universal
history disjointness or the separate production reference-NLL metric:

| English NLL (nats) | Exact pin | Last1 | Last2 |
|---|---:|---:|---:|
| Before exposure | 4.297754 | 4.297754 | 4.297754 |
| Immediate | | 4.503870 | 4.712815 |
| After320 | | 6.152244 | 10.483538 |

The isolated synthetic-only optimization strongly damages ordinary language,
even while old/new synthetic transfer succeeds. Last1 is the smaller and
less disruptive arm and dominates old/new exact performance, but **neither
is acceptable as a complete development correction or production-ready
training recipe**. The next measured corrective should preserve ordinary
language/intent with licensed train-only replay and separate heldout
language/unknown checks, not expand the architecture.

Depth1 trainable476,320 parameters, native block linear weight matrix MAC
component474,112 per position; depth2 trainable966,273, component961,748
per position. Same 44,000 unrelated plus9,917 support tokens and55,935
padded positions over320 test steps but different active block computation,
attention/state transition/backward work; **not compute-matched**.
Observed interference optimizer wall times24.1577s vs34.3578s, not browser
latency. Last1 cap12.65466 clipped282/320; last2 caps12.71281/12.65466
clipped266/320 and272/320.

All304/304 raw exact reply records audited, no discarded rows, total2,304
actual optimizer steps including development/conditional tests. Summary
SHA-256:
3404319da863851ca6673fc956d75862382c978c9c84c5393ed7f8777899066b.

## Reproduce
Use verified exact Cycle129 checkpoint separate from normal training:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_capacity_c129.py \
  /path/to/accepted-checkpoint evidence/zeref-last-block-binding-c129 \
  evidence/zeref-adaptive-consolidation-c129 evidence/zeref-exact-intersection-c129 \
  evidence/zeref-english-001/clarity-heldout.jsonl /path/to/new-output
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_capacity_c129_audit.py \
  /path/to/new-output evidence/zeref-last-block-binding-c129 \
  evidence/zeref-adaptive-consolidation-c129 evidence/zeref-exact-intersection-c129 \
  evidence/zeref-english-001/clarity-heldout.jsonl /path/to/accepted-checkpoint
```

Exact executed source (local imports) in probe-tested.py; repository source
differs only module names. All locked plans, per-step logs, raw complete
replies, environment and independent audit included. No awake/AGI/consciousness
claim, new gate, live QPU, synthetic production training or deployment.
Research attribution: Cory Shane Davis, Cosmic Synapse Theory.

Per-step training journals are stored as deterministic gzip. For auditing a checkout, decompress copies with `gzip -dk /path/to/evidence-copy/*.json.gz` before running the audit. Original bytes match summary hashes.
