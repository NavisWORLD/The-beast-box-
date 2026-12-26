# Lane C named gaps: verified state, exact designs, blockers

Written 2026-12-26 under the lane C commission, disjoint from the
cycle 118 promotion lane. Nothing here touches pin, promotion, export,
gate bars, labels, or training dispatch. Labels stay exact: RECORDED,
RECORDED-derived, SIMULATED, DERIVED, MEASURED only for fresh real
device data. No consciousness claim. Zero em dashes.

## 1. Prime and Psi mouth wiring: exact slot plan, not yet wired

Verified on main 93295f83:

- Prime-spectral is receipt only. `condition54_prime` in
  `world/prime_spectral_projection.py` carries `mouth_wired: false`
  and `gate_conditioned: false`; the landed receipt projects one
  recorded IBM jobs-per-device distribution, so today it is a static
  vector, not a time-varying signal.
- Psi is display and counters only (CST psi model in the cloud app,
  EternityPsi counters in the CNS block). No mouth wire is claimed.
- Mouth geometry today is cond62: slots 0-11 dyn12, 12-17 body,
  18-53 spark, 54-61 step. `cond_in` is the only widening tensor;
  `cond_gain` stays at state width 54. Splicing prime into slots
  18-53 would overwrite trained spark columns and is refused.

Exact zero-init slot plan, when the promotion lane is clear:

- Widen `cond_extra_dim` 8 to 24. New slots 62-77, cond78 total.
  - 62-73: prime core12, `phi[:12]` from the projection, bounded
    [-1, 1], label carried from the source distribution (RECORDED
    for a recorded distribution, SIMULATED for a simulated one).
  - 74: prime body norm, `min(1, ||N42|| / sqrt(42))`, DERIVED.
  - 75: prime bias decay state, `lambda^t` at receipt time, DERIVED.
  - 76: Psi summary, `2 * psi_n - 1` from creaturePsi, label MODEL
    mapped to DERIVED in the cond receipt, bounded [-1, 1].
  - 77: Psi phase, `sin(2 pi * tick / period)` from the live tick,
    SIMULATED.
- Absent or stale source writes exact zeros with mask False and a
  sidecar presence label, same contract as step slots 54-61. Never a
  held-last value dressed as fresh, never a fake measured zero.
- Upgrade must be bit-identical: new `cond_in` columns zero-init,
  every other tensor copied exactly, logits identical at upgrade on
  a fixed probe set, gradient into columns 62-77 nonzero on the
  first training step with a present prime vector, and exactly zero
  gradient contribution when the vector is absent zeros.

Blockers, named exactly, why this lane did not wire it:

1. `upgrade_to_cond62` refuses widening from a nonzero
   `cond_extra_dim` (it raises when extra is already 8). A general
   widen-from-8-to-24 upgrade with the same bit-identical contract
   is new geometry code that must land with its own tests.
2. The prime source must become time-varying before it is a signal:
   a per-cycle recorded distribution receipt on the Onyxx record,
   beside spark_signal and step_signal, with age and presence. A
   constant vector fed every turn teaches a bias, not a sense.
3. Training producer, Talk producer, guest producer, ONNX export,
   and browser brain geometry must all move from cond62 to cond78
   in one reviewed change, or training and serving geometries split
   again. Export and pin files belong to the promotion lane, so
   this cannot land disjoint from cycle 118.
4. Tick synapse block caps currently cover columns 18-53 and 54-61.
   Columns 62-77 need their own bounded block cap and receipt keys
   before any Hebbian write touches them.
5. Gate scoring stays unconditioned, bars A 3.368, B 3.500,
   retention 4.549 unchanged. Proof owed before any mouth claim:
   conditioned versus zeroed versus mismatched A/B on a report
   slice, serving probe logit delta, live Onyxx manifest parity.

Until those five land together, prime and Psi stay receipt and
display only, labelled as such. That is the honest state, not a
missing label.

## 2. Catechism ledger stale at pin 52144: refresh plan

Verified: `evidence/zeref-catechism/ledger.jsonl` holds 4 records,
last `door-52144-2026-12-23-first` at pin 52144. Pin is 55664 cycle
117, with cycle 118 candidate 55984 in the promotion lane. Door
summaries at 55664 exist in coordinator reports (1 pass, 3 partial,
2 miss, rude 0, recollection taught 0 of 8 against control 0 of 8)
but not as verbatim repo receipts with source turn ids, so they
cannot be sealed into the hash-chained ledger from reports alone.
Inventing the missing verbatim replies would break the ledger
contract.

Honest refresh, in order:

1. Wait for cycle 118 to settle so the named pin is stable.
2. Ask the six door checks verbatim at that pin through the Talk
   lane, plus the same recollection taught and control probes.
   Criteria fixed before replies are read. Teacher material labelled
   TEACHER_NOT_BEAST_VOICE, never scored as her voice.
3. Append one sealed record with `beastbox.catechism.seal`, prev_hash
   chained from the 52144 record, verbatim replies, rude and empty
   counted separately, diagnosis labelled as diagnosis.
4. Regenerate counters with
   `scripts/zeref_prime_catechism_receipts.py --check` and confirm
   the Onyxx console counts move from source, not by hand.
5. No heldout teaching, no screen loosening, no gate change. Aimed
   rows, if any, come after the record, through the teaching lane.

## 3. Sensors: server path wired, no MEASURED yet

Verified live 2026-12-26: Onyxx meta tick 1207,
`sensor_status: simulated_heartbeat`, `onyxx_sensors: null` on the
latest record, and no `zeref/sensor-inbox.json` on the
zeref-onyxx-layer data branch. No MEASURED summary has ever been
accepted. That is the state; nothing was fabricated to fill it.

Server-side opt-in path, verified in code:

- Pages sender computes numbers-only summaries on device under two
  independent opt-in toggles, default off, and opens a prefilled
  issue titled `zeref-sensors:`; submitting is the consent receipt.
- `zeref-sensor-inbox.yml` validates with the Onyxx layer validator
  through `scripts/zeref_sensor_inbox.py`: bounded payload, numbers
  only, at least one MEASURED channel must survive the opt-in check,
  exactly-once by submission hash, 15 minute freshness window in the
  cycle consumer. Invalid payloads write nothing.
- The cycle consumer labels fresh device numbers MEASURED, engine
  sky DERIVED, heartbeat sensorium SIMULATED, and Talk carries the
  labels into the prompt and receipt.

Owed proof is device-side only: Cory on iPhone opens Onyxx, turns
sight or sound on, sends a fresh summary, submits the issue, and the
next cycle record shows `onyxx_sensors` present with MEASURED label
and Talk senses_detail carrying it. Until then sensor_status stays
simulated_heartbeat and the iPhone verdict is owed.

## 4. Stale bot PRs 1334 and 1326: disposition evidence

Verified 2026-12-26. Neither was merged or closed by this lane.
Bot auto-PR policy is Cory's call; his veto stands.

PR #1334, Zeref instruct upgrade diary 50728092161, opened
2026-12-21: head 5938156b, 714 commits behind main, mergeable,
mergeable_state unstable, only check is GitGuardian (no CI board,
so not genuinely green). Content is 4 added upgrade-diary docs plus
`evidence/instruct-loop/latest-cycle.json` chain length 43 against
main chain length 27, last main write 2026-12-21T03:45Z. It is the
next instruct cycle, not a regression of that file, but merging a
714-behind bot branch with no CI board is a blind merge. Safe
disposition: cherry-pick the diary docs and the evidence file onto
current main in a fresh PR, run the instruct loop contract tests,
merge only on a green board; or close with a pointer to that fresh
PR. Do not merge as-is.

PR #1326, Zeref self-repair proposals 50728682818, opened
2026-12-21: head 7be07656, 714 commits behind main, mergeable
false, mergeable_state dirty, only check is GitGuardian. Content is
3 added repair-proposal docs plus
`evidence/self-repair/latest-cycle.json` chain length 140 and queue
143 against main chain length 110 and queue 29, and main's copy was
written later, 2026-12-22T01:15Z. The chains have diverged; there
is no honest textual merge of two hash-chained ledgers. Safe
disposition: keep the 3 proposal docs if still wanted through a
fresh PR, and either design a chain-merge that replays queued
failures onto the main chain with receipts, or close #1326 as
superseded by the Dec 22 main write with the divergence named.
Do not force-merge and do not silently drop the queue.

## 5. What this lane landed

- Hebbian telemetry Talk and Onyxx meta: separate PR, receipt only.
- Live-card stale history label and pin step header: separate PR
  on the Pages repo, computed age, no backfilled history.
- This document: designs and disposition evidence for the gaps that
  cannot land disjoint from promotion, device proof, or Cory policy.
