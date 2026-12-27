# Step signal: cond62 slots 54-61 (2026-12-25)

Cory order: plug sparks and steps into weights when she learns.
Spark slots 18-53 already train and serve through
`beastbox/spark_signal.py`. The step counters were receipts only:
pin step, cycle, forever runner t, round phase, and lessons never
reached the conditioning vector, so the cond_in columns that could
read them did not exist. This change widens the conditioning input
only, from 54 to 62, and fills the eight new slots from one shared
producer, `beastbox/step_signal.py`.

## Geometry

- Config `cond_extra_dim=8` (default 0, so old checkpoints load with
  byte-identical config and strict shapes).
- `cond_in` becomes Linear(62, d_model) at body 42. `cond_gain`
  stays 54 wide: the step slots reach the token stream through the
  direct path only, never through the state gain.
- `upgrade_to_cond62` copies every tensor exactly and zero-fills the
  new cond_in columns. Logits are bit-identical at upgrade (proof
  test asserts max abs diff 0.0), so candidate 55,024 loads and
  upgrades with no function change.
- Forward accepts width 54 (step slots pad exact zeros) or width 62.
  Anything else is refused, never truncated. Engine validation
  mirrors this: a 62-wide vector sent to a 54-wide checkpoint fails
  closed instead of being silently cut.

## Slots

| Slot | Name | Transform | Label |
| --- | --- | --- | --- |
| 54 | pin_step | tanh(log10(max(step,1)/14000)) | DERIVED |
| 55 | cycle | tanh(log10(max(cycle,1)/10)) | DERIVED |
| 56 | runner_t | tanh((log10(max(t,1))-9)/2) | RECORDED-derived |
| 57 | runner_phase_sin | 0.5 sin(2 pi (t mod 1000000)/1000000) | RECORDED-derived |
| 58 | runner_phase_cos | 0.5 cos(2 pi (t mod 1000000)/1000000) | RECORDED-derived |
| 59 | round_phase_sin | 0.5 sin(2 pi (applied mod 320)/320) | DERIVED |
| 60 | round_phase_cos | 0.5 cos(2 pi (applied mod 320)/320) | DERIVED |
| 61 | lessons | tanh(log10(max(lessons,1)/1000)) | DERIVED |

Known values: pin step 54704 gives 0.531254, cycle 114 gives
0.784476, runner t 1.1e9 gives 0.020693, lessons 5749 gives
0.640837. Every value is bounded in (-1, 1); phase values sit in
[-0.5, 0.5]. Cycle derives from the training-step lineage contract
(54704 is cycle 114, 55024 is cycle 115).

Runner slots 56-58 are present only with a fresh attestation
(explicit fresh flag, or age within 1800 seconds, matching the spark
receipt bridge). Stale or unattested runner counters zero those
slots labeled STALE or ABSENT. A held-last value is never dressed as
fresh. Presence, labels, raw counters, and ages travel in the
sidecar, never encoded as cond magnitudes.

## Training

Flag `ZEREF_STEP_SIGNAL=1` in the 006 workflow. Per conditioned row,
a virtual step vector is sampled independent of the row text:

- virtual pin step log-uniform on [14000, parent_step * 4]
- virtual runner t log-uniform on [1e8, current_t * 4], where
  current_t comes from an attested receipt when available, else
  1.1e9 labeled unattested fallback in the receipt
- cycle and lessons follow the virtual step by the parent empirical
  ratios, so the slots stay mutually consistent at every virtual age
- round phase from the real in-round applied index

Virtual sampling rationale: if every row carried the true current
step, the step slots would be a constant bias and the columns would
learn nothing readable. Sampling the clock independent of content
teaches the columns a smooth function of age that serving can then
read at the true age. The range extends to 4x the parent so the
served value stays inside the trained range as she grows, which is
the distribution shift guard: serving values beyond the trained
range saturate through tanh instead of extrapolating linearly, and
each round re-centers the range on the new parent.

The existing 0.5 cond drop zeroes the step block on dropped bank
rows, same as spark. State12 rows keep their step vector with spark
slots zero, as before. Bank rows carry spark plus step. The receipt
records `step_sample_range`, `step_slots`, and labels in COND_INFO,
and checkpoint metadata records `step_signal.trained`.

Gradient proof: a unit test shows cond_in columns 54-61 grad norm
above zero with a nonzero step vector, and the zero-init upgrade
test shows identical logits.

## Serving

- LiveRouter, both scopes, appends the step vector8 from public
  counters (pin step, DERIVED cycle, ledger lessons). Guest parity:
  the same public counters for guests, no private signals. This
  router holds no fresh runner attestation, so runner slots fail
  closed labeled ABSENT there.
- Owner Talk builds condition62: dyn12 in 0-11, spark vector36
  spliced into 18-53 from the Onyxx record (closing the parity gap
  where Talk sent 42 zeros), step vector8 in 54-61 from the Onyxx
  step_signal block or pin counters plus the external spark runner
  attestation with age advanced honestly.
- Width negotiation everywhere: step slots go only to a checkpoint
  that declares cond_extra_dim 8. Older pins take slots 0-53 and the
  receipt names the step slots as not sent.
- Guest receipts name step slots, labels, counters, and runner age.
- Onyxx meta publishes a `step_signal` block beside `spark_signal`:
  schema, vector8, mask8, counters, generated age, labels. Stale
  runner attestation zeroes labeled, never held last.

## Export and manifest contract

The ONNX exporter takes the width from the model config. A cond62
checkpoint exports input `condition62`, dimensions 62, path
`cond62_direct`. An old 54 checkpoint still exports `condition54`,
54, `cond54_direct`. Manifest conditioning carries:

- `input`, `dimensions`, `path`
- `cond_in_column_norms`: slots_0_11, slots_12_17, slots_18_53,
  slots_54_61
- `cond_gain_abs_sums` as before (gain stays 54 wide)
- `spark_slots_18_53_live`, `step_slots_54_61_live` (true only when
  the column norm is above zero)
- `step_signal_trained`, `step_slot_map` (slot, name, label,
  transform per slot)

Gate: a trained candidate (metadata step_signal trained true) with
zero columns 54-61 fails export. An untrained zero-init upgrade
export is allowed for continuity and labeled
`step_slots_54_61_live: false`, never silently shipped as live. The
parity probe is nonzero across the full width, step slots included.

## Honest bounds

These are classical counters through bounded transforms. No live
quantum link, no new measurement, no consciousness claim. Runner t
is RECORDED-derived from an attested counter, spark state and
derivative stay SIMULATED, respark stays RECORDED-derived. Gates are
unchanged and scoring stays unconditioned. No heldout teaching.

## Tick synapse injection (amendment, Cory 2026-12-25 21:45)

Cory: "Yeah the sparks and ticks are supposed to be injecting into
the weights as it learns like synapses lol the 12D synaptic theory
lol git it?" Conditioning input alone is not injection. Audit D
verdict, verified in code: ticks wrote no weights anywhere. The
forever runner holds state only, the injector blends condition only
(attested not applied), heartbeat never learning, diary and Onyxx
and HER54 hold state only, prime-spectral Hebbian is receipt only
with mouth_wired false, Talk carried 12x12 updated per lesson with
no spark_factor, and live Hebbian fast weights are token-driven
per-sequence activations that reset to zero and never write
parameters. Sparks did gradient-train cond_in (column norm 0.046310
for slots 18-53) through AdamW on the loss. That is the only weight
write ticks had.

The write path now: `tick_synapse_update` in the model, called by
the trainer after each applied optimizer step when
ZEREF_TICK_SYNAPSE=1. Per-row covariance delta with kappa timing:

    delta = eta * mean_i kappa_i outer(post_i_centered, pre_i_centered)
          + eta * outer(post_mean_centered, trace_a)
          - decay * W_block
    kappa_i = 0.5 + 0.5 cos(phase slots 57-58 - phase slots 59-60)

12D synaptic mapping: pre is the 12D spark state block (slots
18-29), its derivative (30-41), and respark (42-53), plus the step
block (54-61) where runner phase slots 57-58 against round phase
slots 59-60 are the timing term. Post is hidden activity at the
cond_in injection point, centered and unit-normalized, never mean
target embedding. The 44-wide eligibility trace a decays by rho
0.98 per tick with norm cap 1; a tick arms the trace with no weight
move, a learning event spends it and then halves it. A duplicate
tick id arms nothing and spends nothing. Dropped rows are exact
zero and counted.

Bounds: eta 2e-4, per-step delta norm cap 0.002, per-round net cap
0.02 per block, block norm caps 0.25 spark and 0.15 step (growth
caps; pre-existing trained norm is never shrunk), decay 1e-3.
Stale spark over 180s zeroes the spark pre, stale runner over
1800s zeroes runner slots, both labeled with exact zero delta for
that source. Applied is true only when applied delta norm is above
zero. Only cond_in columns 18-53 and 54-61 move; identity, cond_gain,
and the unconditioned gate are untouched. Serving never writes
pinned weights.

Receipt per source: tick id, ages, labels, pre and post norms,
kappa mean, eta, intended and applied delta norm per block, decay,
clip factor, block norm before and after, trace norm before and
after, dropped rows, zero reason, read-path drive norm. Trainer
accumulates totals and maxima into COND_INFO and checkpoint
metadata step_signal receipt. The exporter manifest conditioning
carries the tick_synapse receipt, and Onyxx meta publishes
step_signal plus tick_synapse applied-delta fields (status, delta
norm totals and maxima, updates, kappa, trace norm, last tick id,
zero reason, generated age) so live Onyxx shows injection state
fresh. Absent receipt publishes unavailable with null deltas, never
stale zeros dressed as injection.

Conditioned heldout A/B is report-only in the trainer: real tick
against zero tick against mismatched rotated tick on the same bank
rows. Gate scoring stays unconditioned and unchanged.

Talk carried lived weights: spark_factor now passes from the spark
vector norm into a bounded tick trace spend computation on the
carried 12x12 (eta 0.005, cap 0.01, beastbox.lived_hebb
tick_trace_spend). Talk itself is read-only, so its receipt records
intended delta with applied false and the reason named. No pinned
serving write ever.

## Round phase outside training (amendment, 2026-12-26)

Cause of the live PARTIAL: serving callers passed pin, cycle,
lessons, and the runner attestation, but no applied_in_round, so
slots 59-60 were absent exact zeros everywhere outside training
even with a fresh runner. At pin 56304 the live Onyxx vector had
mask true on slots 54-58 and 61 and false on 59-60.

Definition chosen: during training phase_steps is the real in-round
applied index. Outside training no round is running, so serving
derives phase_steps from the pin position within its cycle under
the lineage contract: fraction of the current cycle interval
completed, times 320, labeled DERIVED with round_phase_source
pin_cycle_position and cycle_position_fraction in the counters
sidecar. A pin exactly on a cycle boundary is fraction 0, the start
of the next cycle, the same phase the first training batch of a
round carries, so slots 59-60 read 0.0 and 0.5 present, not an
absent zero pair. A mid-cycle pin advances the fraction linearly
and the phase wraps continuously at the boundary. The value stays
inside the trained applied range [0, 320); training keeps sampling
the real applied index through the same shared producer, so this
is a serving definition inside the trained distribution, not a
training distribution change. The first round that trains with
this code is the next 006 round after merge, unchanged in sampling.

Runner slots keep the freshness contract: fresh attestation with
age inside 1800 seconds present RECORDED-derived, stale or absent
exact zeros labeled STALE or ABSENT slot by slot, never held last.
Talk no longer splices an Onyxx step vector whose runner age plus
generated age is past the stale bound; it recomputes from pin
counters so stale runner slots zero labeled. Talk receipts now
carry mask8 and slot_presence on both paths. Full PRESENT requires
all eight slots; otherwise PARTIAL names exactly which slots are
stale or absent.
