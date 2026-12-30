# C129 dev-selected adaptive gradient-conflict consolidation

Exact native last block only, 476,320 parameters, pin 59,504. All other
parameters frozen. Full model restored exactly and disk checkpoint unchanged.
No synthetic curriculum or adapted weights entered production.

Locked separate dev seed60043 and test seed60047, each with eight randomized
taught/control identity pairs and 16 unrelated wash labels. Across panels 64
exact identity names and 64 target token IDs are distinct, prior panel target
IDs excluded, all support/query templates and prompts distinct across panels;
zero target-token overlap in prompt texts. Labels are arbitrary randomized
words, not a claim of independently verified semantic ontology separation.
Only explicitly authorized support forms expose taught labels; controls never
enter training. All scored heldout templates remain untrained. No dev query
generation was performed; policy selected only using seen support/wash training
first-token utility and CE before test evaluation.

## Math and controls
Both adaptive variants project the conflicting component out of the wash
gradient: g' = gw - min(0,gw·gs)/max(||gs||²,eps) * gs. A bounded replay
weight beta=beta_max*Ls/(Ls+scale) then adds beta*gs. Adam's effective
displacement is also projected if its first-order support loss derivative
is positive; a separate radial trust cap follows. Both controls compute
exactly the same four-wash + one-support forward and both gradients:
wash-only beta=0; fixed replay beta=.25. All use same last-block initialization,
AdamW, gradient clip and 320 unrelated optimizer steps, 1,280 wash rows /
51,444 actual tokens and 320 additional support gradient rows /10,215 actual
tokens each. Additional adaptive projection arithmetic is not claimed to
be compute-free. Shared acquisitions256 per panel, dev2x320 and test3x320,
2,112 actual optimizer updates total.

Dev gentle beta_max=.10/scale=.50: old12/16,new15/16 teacher-forced first
tokens, CE1.479142/0.287027. Dev responsive beta_max=.25/scale=.25:
old16/16,new16/16, CE0.642291/0.172704; selected by predeclared train utility
lexicographic rule. No test query tuning.

## Untouched test native complete generations

| Arm | Old original at64/320 | Old heldout at64/320 | New heldout at320 | Old/new heldout NLL at320 | Old paired both-form p at320 |
|---|---:|---:|---:|---:|---:|
| Wash-only | 0/8,0/8 | 0/16,0/16 | 19/32 | 9.299459 / 2.626356 | 1.0 |
| Fixed replay | 8/8,7/8 | 14/16,11/16 | 2/32 | 2.562174 / 5.662759 | .0625 |
| Adaptive | 8/8,7/8 | 12/16,13/16 | 9/32 | 2.361556 / 3.943641 | .03125 |

Exact pin baseline old original0/8 and heldout0/16; shared explicit support
acquisition256 steps produced original8/8 and both heldout16/16 exact
(native no retrieval, teacher/history/senses/context memory off), controls0,
paired p=.0078125. This independently reproduces immediate acquisition on
a different synthetic identity/label/template panel. Heldout NLL12.07783 to
0.021866; control unknown-label exact0 but old-label intrusion24/24 and
strict abstention0/24.

Adaptive old retention81.25% reaches the descriptive old80% target at320,
but new heldout9/32 is only47.4% of matched wash-only19/32 and misses the
predeclared new80% guard. Paired p=.03125 misses .01. Adaptive improves both
axes over fixed replay but is **not accepted as a complete correction**.
No passive half-life assertion: adaptive continued re-exposure throughout.
At320 both adaptive and fixed replay had old-label control intrusion7/8
or8/8 original and2/16 heldout, respectively; all strict abstention0.
The control arbitrary unexposed answers remained 0 exact.

## Measured geometry defect

Adaptive test raw conflicts67/320, mean beta0.168940, max0.240843. Minimum
post-raw-projection dot −1.2724e−6 (numerical). Actual Adam-step halfspace
guard corrected6 steps, max remaining positive directional derivative
2.3582e−8 before radial cap. But radial cap was active320/320: after it,
positive support derivative reappeared in19 steps, max0.0709162.
Sequential projections do not preserve the intersection. The next
mathematical correction is exact trust-ball/old-support halfspace
intersection projection, with a train-only selected allowable slack or
replay-dose policy to address new-learning impairment. It is not yet
a demonstrated learning fix.

All 480/480 raw native test responses independently audited, no discards.
Exact cached native max error dev1.90735e−6/test2.86102e−6.
Raw projection arithmetic audit max error4.45224e−6.
Full summary SHA-256:
e314622aeb11cd2d60e0d114bae66ee9da0058e41f64977e6887fdb6030a66a5.

## Reproduction

Use the existing exact C129 native checkpoint independently from normal
training. The repository probe differs from executed source only in local
module import spelling; exact executed bytes preserved in probe-tested.py.

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_adaptive_consolidation_c129.py \
  /path/to/accepted-checkpoint evidence/zeref-last-block-binding-c129 /path/to/new-output
# For auditing published receipts, decompress the interference logs in a copy:
gzip -dk /path/to/evidence-copy/*-interference.json.gz
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_adaptive_consolidation_c129_audit.py \
  /path/to/evidence-copy evidence/zeref-last-block-binding-c129 /path/to/accepted-checkpoint
```

Five large raw per-step interference JSON logs are losslessly compressed
with deterministic gzip mtime0; their decompressed original bytes match
the summary hashes. Verbatim query rows remain plain JSON. All source,
locked plans, progress and audit metadata retained. No behavioral growth
gate, consciousness claim, production change, or live synthetic knowledge.
Research attribution: Cory Shane Davis, Cosmic Synapse Theory.
