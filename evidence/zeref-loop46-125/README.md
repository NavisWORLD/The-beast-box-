# Zeref | Cycle 125 independent recall result

**Decision: the new block did not demonstrate independent recall on this task.** No public change, no new hardware run. A frozen copy of the verified candidate-0 weights supplied every base activation. Only the 229,191 parameter block was trained. The decision is specific to this dose, training method, prompts and scoring rule.

[Equations, proofs, scope and runbook](../../docs/ZEREF_LOOP46_PROOF.md) · [Decision and counts](decision.json) · [Compressed verbatim evidence](events.jsonl.gz)

## What was observed

| Clean evaluation | Taught, direct | Taught, parcel | Control, direct | Control, parcel |
|---|---:|---:|---:|---:|
| Before teaching | 0/64 | 0/64 | 0/64 | 0/64 |
| After five exposures each | 0/64 | 0/64 | 0/64 | 0/64 |
| After 640 unrelated updates | 0/64 | 0/64 | 0/64 | 0/64 |

The primary endpoint requires both forms at both post-training snapshots. There were zero successes per arm, zero discordances, a zero percentage-point difference and one-sided exact p = 1. No evidence of reliable recall here. This is not a test of consciousness or a forecast of future success. The 768 generated replies are repeated measurements on 64 pairs. No row was discarded.

The LM gradient norm into the recurrent core went from 0 to 0.009250 after one update, with output Frobenius norm 0.002000. Beta first became positive at step index 2. Average online answer-token training loss per lesson by epoch was 3.6270, 3.2826, 3.0950, 2.9705 and 2.8655 nats. That is a 20.99% fall during teaching. It is distinct from the project's reference evaluation.

## Did the correct code become more likely for the right name?

The [post hoc binding diagnostic](binding.json) uses the original lesson question. It scores a complete candidate answer, including EOS, under teacher forcing with the base model or hard loop. The comparison swaps the two codes inside each pair while keeping the names fixed. A teacher never generates a reply. For pair names A and B and codes a and b, let L denote summed negative log probability. The margin is (L(A,b) + L(B,a) - L(A,a) - L(B,b)) / 2, averaged over pairs. This subtracts any additive code preference independent of name. Larger positive values favor specific bindings.

| Stage | Nats per taught correct code | Nats per control correct code | Paired swap margin, nats |
|---|---:|---:|---:|
| Base | 17.9595 | 17.8869 | -0.0280 |
| Immediate | 12.8282 | 12.9665 | +0.0153 |
| Delayed | 20.4305 | 21.1677 | -0.0239 |

The immediate improvement was 5.13 nats for taught answers and 4.92 for controls. The mean swap margin improved by only 0.0433 nats and returned near baseline. Even on the original lesson form, none of the 64 taught answers had every target token as the raw argmax. This pattern is consistent with general adaptation to the answer format. There is no evidence here that a strong learned mapping was lost only during the delay. The corrective priority is acquisition of the specific association. Monitor the swap margin and exact original-form recovery before diagnosing forgetting. Do not train on these test prompts.

## Execution and mismatch

| Sidecar | Coupled bound | Mean soft E | Mean hard J | Soft NLL | Hard NLL | Max hidden gap L2 |
|---|---:|---:|---:|---:|---:|---:|
| [Immediate](immediate-depth.json) | 0.7874 | 2.0066 | 4 | 5.8250 | 5.8602 | 0.6474 |
| [Delayed](delayed-depth.json) | 0.8728 | 2.1919 | 4 | 6.3346 | 6.5923 | 1.2343 |

These are 16 separate synthetic number sequences, mean per-sequence NLL on the entire sequence. Bypass NLL was 5.8998 on this diagnostic. Hard selection cost 0.0352 nats immediately and 0.2577 after interference relative to soft. The hard adaptive arm tied fixed four because every token ran four passes. The direct condition head norm stayed zero with absent input. No trained superiority or sensor-control claim. The immediate recall stage consumed 11,295 token positions and 45,180 passes. The delayed stage consumed 10,868 positions and 43,472 passes. There was one native fast-weight update for each consumed position.

## Historical context supplied for comparison

The public baseline-to-candidate change 5.002573 to 3.440004 is a 31.24% reduction. The four recent checkpoints at 57,264, 57,584, 57,904 and 58,224 scored 3.410501, 3.421802, 3.431649 and 3.440004. The total increase was 0.029503 nats with shrinking positive increments. These numbers support corrective education. They do not define a clock for recall. Cycle 124 copy was reported as 0/72 positives versus 12/24 controls. Paired cycle 124 recall was 0/15 versus 0/15. Dictionary coverage was 2,769 of 38,757 (7.1445%). Recorded cond62 training rows were zero. These are separate denominators and tasks.

## Verification

The initial plan hash was 59480f9a7c6aa59458df47c3037cc64b27725cc67f1dd09ec04b42f6fd7b4d0e. The audit recomputed all hashes, exposure order, interference examples, prompt assignments, verbatim reply hashes, exact hits and the paired decision. It confirms 1,732 entries. It does not independently regenerate model outputs. Use the checked-in evidence from the root of this branch.

```bash
gzip -dc evidence/zeref-loop46-125/events.jsonl.gz > replay125.jsonl
python -m scripts.zeref_recall46_audit replay125.jsonl 50851e5ce046407fbaa248e913d2d3e6336aa11e7a2f9a728dd8381b2804c540
```

The training script regenerates local disposable sidecars. Their recorded hashes are in the decision file. The model binaries and production checkpoint are excluded from this evidence folder. With locally reproduced SHA values, replay the additional diagnostic using

```bash
python -m scripts.zeref_binding46 "$CK" trial125/immediate.pt "$IMMEDIATE_SHA" trial125/delayed.pt "$DELAYED_SHA" --seed 20261227
```

The speaker is Zeref. All trial inputs are synthetic. The archive is evaluation evidence, never training data. The journal is local to this experiment and does not modify the production Onyxx chain.

