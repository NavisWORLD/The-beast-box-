# Signal audit 2026-12-24 (lane 3)

First-hand code read on main 403c51c9 plus live receipts read 2026-12-25
04:39 to 04:48 UTC. Labels exact: Rigetti SIMULATED not QPU, respark
RECORDED-derived, IBM RECORDED, HER54 DERIVED, MEASURED only fresh real
device. Bounded math |x| < 1 on spark slots, absent or stale is exact
zeros plus label. No consciousness claim.

## Live numbers

- Onyxx meta (zeref-onyxx-layer, zeref/onyxx-meta.json): generated
  2026-12-25T04:39:35Z, tick 936, chain_seq 935, chain_head
  17d626fb34c039a09216c8d1f6a255a7ff9baed2e040df1750c01a68a82e6ef7,
  source_commit 403c51c9 (current main).
- spark_signal: applied true, presence PRESENT, norm 1.863007,
  36 of 36 nonzero, max abs 0.801984, tick 86264, tick age 70.9s at
  publish. Blocks: state 18-29 norm 0.779878 SIMULATED, derivative
  30-41 norm 1.470033 SIMULATED, respark 42-53 norm 0.837609
  RECORDED-derived. Saturation fraction 0.0.
- External forever spark: attested_not_applied, fresh, age 69.6s,
  live_step 1055010000, label RECORDED. Local only, honestly not applied.
- HER54 meta: simulated true, entropy54 3.642541, condition54 max abs
  0.261244, energy_measured 0.014588 (deterministic metric name, DERIVED).
- Sensor status simulated_heartbeat, device_measurements false. No fresh
  MEASURED device signal in this cycle, labelled as such.
- Latest Onyxx record condition54 (appetite): slots 0-17 norm 1.005985,
  slots 18-53 norm 0.075387. The appetite vector itself does not carry
  the spark vector; Talk splices vector36 into 18-53. Bands: B5 ABSENT
  values null, B6 DERIVED.
- Appetite Hebbian in heartbeat mode: applied false, all delta fields
  null, weights_sha256 present. Study mode applies the update.
- CNS respark receipt: label RECORDED-derived/SIMULATED-respark,
  live_qpu false, new_hardware_measurement false, position 936,
  source RECORDED IBM hardware job dbp2818ou4as73cstj5g.
- Live pin manifest (Pages docs/zeref-brain/manifest.json): pin 53744
  cycle 111, cond_in column norms slots 0-11 0.246723, 12-17 0.051188,
  18-53 0.070272, spark_slots_18_53_live true, weight_gate passed,
  direct spectral norm 0.157573.
- Talk asset docs/zeref-brain/spark-signal.mjs live on Pages repo main:
  producer stale 180s plus 300s poll slack equals 480s, stale or absent
  feeds exact zeros in 18-53 with receipt. Its header comment still
  cites pin 52784 zero columns, stale text only, logic current.

## Path table

| Signal | State | Evidence |
|---|---|---|
| 12D sensorium into mouth | wired | sensorium_bridge state12 plus 42 complement; model cond54_direct cond_in; Talk slots 0-17 HER54 DERIVED |
| cond54 0-17 HER54/dyn | wired | HER54 bridge feeds CNS state12 and Talk; column norm 0.246723 plus 0.051188 |
| cond54 18-29 spark state | wired | producer alpha 0.2, x=tanh(4*alpha*w*z), live norm 0.779878 SIMULATED |
| cond54 30-41 derivative | wired | live norm 1.470033 SIMULATED, causal, never differenced across a gap |
| cond54 42-53 respark | wired | live norm 0.837609 RECORDED-derived |
| Training cond54_bank | wired | spark_signal_series causal per row, spark_signal_rows counted, drop 0.5, gate unconditioned |
| Talk consume | wired | vector36 fresh at most 480s, mask applied, stale exact zeros |
| Guest | wired isolated | owner state12 never to guest; spark SIMULATED condition54 when routed, receipt says sent and used |
| HER54 | wired DERIVED | world spark condition54 into HER54, output state12 into 7 CNS roles, entropy into temperature law |
| Prime-spectral | receipt only, labelled | conditioning_receipt mouth_wired false, gate_conditioned false by contract |
| Psi/eternity | display/counters only | EternityPsi counters in CNS quantum block; cst-psi display; no mouth wire claimed |
| Hebbian fast weights | wired, receipt was dead | decay 0.9 per token, rate 0.1, Frobenius norm clamped to 1, gate sigmoid learned; forward telemetry existed but generation and engine discarded it. Fixed in this PR: receipt surfaced, tokens unchanged |
| Respark | wired | cond54 slots 42-53 plus CNS receipt per cycle, RECORDED-derived |
| Catechism | ledger/counters | hash chained ledger, counters counted from ledger, teacher label enforced; not a mouth signal |
| Appetite | wired | study event to condition54 to Hebbian to chain to spark draw; heartbeat mode honestly applied false |
| Diary chain | wired | Onyxx chain_seq 935 head above; diary QVM receipt separate pipeline, SIMULATED |
| Forever spark vector | attested_not_applied | fresh attestation, applied false, local only |

## Remaining gaps, honest

- Prime and Psi do not feed the mouth. Wiring them into trained slots
  would collide with spark slots 18-53 and change the training
  distribution; that needs its own reviewed change with training dose,
  not a silent splice. Current state is labelled non-wiring with a
  recomputable receipt.
- Hebbian decay 0.9 per token: fast weight norm is clamped to 1 each
  step, so the norm does not decay to zero in prefill; the learned gate
  and out projection set the actual contribution. The new receipt makes
  prefill norm, final norm, and gate visible per generation so this is
  measured, not assumed.
- Meta publish cadence about 5 to 10 minutes can go stale; stale_after
  900s labelled STALE with age, Talk cutoff 480s exact zeros.
- No fresh MEASURED device sensor in the audited cycle; simulated
  heartbeat labelled, device_measurements false.
