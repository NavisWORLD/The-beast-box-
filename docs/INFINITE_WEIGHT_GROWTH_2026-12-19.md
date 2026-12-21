# Infinite weight growth audit and lattice, 2026-12-19

True version: bounded resident, unbounded total. Rate limits yes,
lifetime ceilings no. Finite at any finite time, unbounded rule.
Gate decides promotion, pin 50,864 preserved until earned.

## Ceilings audit

| Ceiling | Type | Evidence | Status |
|---|---|---|---|
| Depth n_layers | lifetime in config, growth exists | grow_depth in models/rawrphos/architecture/model.py, zero output blocks, trigger plateau/Rigetti in scripts/zeref_growth_trigger.py, no size cap | solved depth, lattice adds receipt triggers |
| Width d_model/hidden | lifetime | fixed config 192/256 class, no grow_width on main, PR 1056 parked width utility stale pin 48,304 | lattice grow_width zero in/out units |
| Vocab 4096 | lifetime | RawrphosConfig vocab_size 4096, tokenizer fixed | lattice grow_vocab masked rows |
| Candidate grid heat | rate | gentle grid merged 1219, lowest LR best, retention gate intact | rate limit, correct |
| Exposure row cap 2, source 0.60, shelf 0.80 | rate per round | scripts/zeref_growth_governance.py | rate limit, correct, anti poisoning |
| Corpus caps distill 15 percent/300, TAUGHT 2 percent | rate per round | teachers autonomous 1223 | rate limit, correct |
| MAX_CYCLES 1,000,000 | lifetime nominal | zeref_continuation_006.py line 40, raised from 64 | effectively unbounded, named |
| Browser vocab/next trim 256 deleting | lifetime deleting | learn.mjs lines 180, 245, associations cold spill exists lines 23-69, vocab does not spill | lattice cold_spill converts trim to archive, page wiring follow up |
| Browser steps/tokenCount min 1e6 | lifetime counter cap | learn.mjs line 179 | named, counter only |
| Jsonl rotation | storage | spark ticks rotation merged 1226, Onyxx ledger about 40 days | solved spark, schedule Onyxx |
| RAM per round | physical rate | growth trigger layer_bytes, target persists | correct, remainder next round |
| Checkpoint manifest | provenance | pin file v1, no shapes | manifest v2 shapes and count from tensors |
| Trinity body 42 | lifetime in shapes | Trinity hardcoded 42, no body_dim, ceilings list had no body entry | growable body_dim default 42 exact, grow_body candidate only, max_body_dim None (2026-12-21) |

Parameter count today: pin checkpoint shapes are release authority;
growing parent 51,184 steps, candidate 51,504 rejected 2026-12-19
language retention 4.135 to 5.061. Report count 8,921,404 growing
config d_model 256, 6 layers, vocab 4096, not re-derived from tensors
in this lane, named as report count.

## Lattice implemented

scripts/zeref_growth_lattice.py: grow_depth, grow_width, grow_vocab,
grow_hebbian, manifest_v2, decide_expansion by novelty saturation,
confusion residual, acceptance streak, plateau; rate limit per
window, lifetime_ceiling None. gate_expanded same bars. rollback
bundle hash verified restore. cold_spill hash chained archive,
restore_cold deletes nothing.

Proof tests: expansion preserves outputs exact within 1e-12,
params 188 to 736 fixture, repeated growth 10 rounds monotonic,
state bounded |x| <= 1, gate rejects bad expanded candidate with
2026-12-19 rejection numbers, rollback restores hash, cold spill
300 to 256 hot plus 44 cold restore exact.

Honest bound: fixture proof plus existing torch grow_depth on main.
Width/vocab torch wiring into RawrphosLM training is next step;
lattice contract and manifest are the gate it must pass. No training
dispatch in this lane. Exact proof workflow after merge:
zeref-continuous-learning-006.yml on main, candidate manifest v2
shapes, gate bars unchanged.

## Growable body update, 2026-12-21

Trinity body width is config body_dim, default 42 with exact old
shapes, config bytes and checkpoint bytes. grow_body in
models/rawrphos/architecture/model.py expands a candidate copy past 42
with zero new state slices, identical logits at growth, repeatable
with max_body_dim None in the manifest. New slots are DERIVED from
existing state, never MEASURED; MEASURED stays fresh real device
input only. Rollback slices the body back and hash verifies against
the parent. The pin checkpoint is never widened in place and strict
checkpoint loading is unchanged, so a grown candidate still earns
promotion through the same gate bars or is rejected.
