# Cycle 129 independent support-exposure diagnostic (report only)

This is a separate isolated, bounded test using the actual native Cycle129
checkpoint at pin 59,504. The public release archive SHA-256 and complete
checkpoint manifest were verified before execution. The only trainable parameter
was the existing `hebbian.out.weight`; the 46-layer base, HER54, cond62,
remaining Hebbian tensors and identity chain were not modified. No model was
exported or deployed. The original projection was restored exactly, all other
native parameter bytes hash identically before and after, and the disk checkpoint
still matches its production hash. There is no new quantum device signal.

The plan locks seed 60031 before reading any outputs: eight independently
randomized taught/control synthetic identity pairs, separate 16-label unrelated
wash set, distinct target tokens and identities, and two untrained query forms.
There is no target-answer lexical overlap in any prompt. Each taught item had
51 to 74 actual optimizer support draws, with an explicit answer-token and EOS
target on the training statement form. Controls never enter optimizer input or
targets. All 128 support updates and subsequent 1,280 unrelated updates
optimize only the native output projection using exact captured native hidden and
Hebbian read tensors. The maximum replay-to-native logits error on the captured
support states was 1.1444091796875e-5. Native complete generation is used for
every scored query, with teacher, retrieval, history, senses and context-memory
off, no forced target or stop token, max eight generated tokens, temperature zero.

| Stage (unrelated updates) | Taught exact | Control exact |
|---|---:|---:|
| Before exposure | 0/16 | 0/16 |
| Immediate (128 exposure updates) | 0/16 | 0/16 |
| 64 | 0/16 | 0/16 |
| 320 | 0/16 | 0/16 |
| 640 | 0/16 | 0/16 |
| 1280 | 0/16 | 0/16 |

All 192 planned raw replies scored, no discards; both-query-form exact paired
test at the identity level gives p=1 at every stage. Projection delta norm
reached the fixed cap of 40.0. Acquisition first/last minibatch loss was
9.885723/7.787683; minibatches differ so this is not a fixed-dataset CE
comparison. Original support-form complete generation was not scored. The
result does not establish acquisition, retention, or independent recollection.
It falsifies this specific bounded projection-only transfer attempt, not the
whole native architecture or an eventual alternative approach. It does not
invalidate separate explicitly source-assisted contextual retrieval research.

This synthetic diagnostic is not the deployed current-pin normal-round
recollection measurement, which remains 0/15 taught and 0/15 control using
actual kept optimizer exposures in workflow run 52603492395. This experiment
neither changes a behavioral growth gate nor claims wakefulness.

Reproduce on a separately downloaded/pinned C129 native checkpoint:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_independent_exposure_c129.py \
  /path/to/accepted-checkpoint /path/to/new-output
python scripts/zeref_independent_exposure_c129_audit.py /path/to/new-output
```

All prompts/targets are original synthetic test-only materials, not training
curriculum, and should remain out of future optimizer/replay datasets except
for this explicitly isolated protocol. Raw replies, locked plan, progress,
summary and independent audit are included. Source and runtime package versions
are in `environment.json`. Research attribution: Cory Shane Davis, Cosmic
Synapse Theory.
