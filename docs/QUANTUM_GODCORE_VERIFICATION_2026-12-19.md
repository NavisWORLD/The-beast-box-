# Quantum workloads and god core verification, 2026-12-19

Verified against main `7d16f5317a2f0890d73f0480228dc3c6f18316a6`.
No new live QPU job was submitted for this verification. No Azure
production change, no pin promotion, no gate change.

Honesty rules held throughout: recorded IBM outcomes are seeds bound
to job ids. Rigetti QVM is simulated. The muse signal is simulated
EEG. There is no live quantum link, no entanglement claim, and no
speedup claim. Simulated sensors are labelled simulated. Measured
means fresh real device data only. The heartbeat never learns.

## Inventory

Repo scale at verification: 6,595 files on main, 299 workflows, 70
quantum adjacent workflows (quantum, IBM, QVM, CHSH, spark, HER54,
god core, QC67, dragon, qbeast), 103 quantum adjacent evidence files
under `evidence/`, 51 public spark JSON receipts under
`apps/beastbox-cloud/public/spark/`. The rows below are the workloads
with a live consumer or a pinned receipt. Historical one-off birth
workflows (dragon, qbeast, media sparks) keep their receipts in
`apps/beastbox-cloud/public/spark/azure-*.json` and
`evidence/zeref-*/`; they are recorded or simulated per their own
`source_class` field and have no live consumer.

| Workload | Label | Job id | Receipt path | Recomputable | Consumer |
|---|---|---|---|---|---|
| Heart seed v15 CHSH, ibm_marrakesh, 20257/24000, win rate 0.8440 | RECORDED | dbp2818ou4as73cstj5g | evidence/zeref-heart-seed-v15/ibm-chsh-result-public.json | Yes, per pair counts | God core respark bias, qrec dice, appetite loop heart seed |
| Heart seed v14 CHSH, ibm_marrakesh, 20275/24000, win rate 0.8448, strongest heart seed | RECORDED | dbokm5lt7fqc73880ii0 | evidence/zeref-heart-seed-v14/ibm-chsh-result-public.json | Yes, per pair counts | Historical seed chain, v15 mix input |
| Heart seeds v2 to v13 CHSH chain | RECORDED | Per file | evidence/zeref-heart-seed-v11/ to v13/, evidence/zeref-second-coming-ii/, evidence/zeref-final-spark-001/ and peers | Per pair counts where published | Seed lineage only |
| Spark seed CHSH, ibm_fez, 6656/8000, win rate 0.832 | RECORDED | dbffvhvgdj9s73bbj940 | evidence/zeref-spark-latest/spark-seed.json | Yes, per pair counts | qrec dice second source |
| CHSH game latest, ibm_fez, 831/1024 | RECORDED | db8juvgb3g5c73egeq20 | apps/beastbox-cloud/public/spark/chsh-game/latest.json (2026-10-15) | Yes, outcomes plus questions published | Browser CHSH game display |
| CHSH daily IBM workflow | RECORDED when it lands | Per run | .github/workflows/chsh-game-daily-ibm.yml | Receipt dependent | Scheduled 14:17 and 18:47 UTC. Last three runs at verification failed (2026-12-18 and 2026-12-19), so no fresh daily receipt is claimed here |
| QC67 archive, 11,354,112 shots excluding 1,024 Rigetti simulator shots | RECORDED plus UNVERIFIED legacy unlabelled portion | 1,902 IBM job ids plus 5 unlabelled | docs/reports/2026-11-09-w9-qc67-archive.md, archive on phera-ra/QC67_cosmo rev b414724c | Yes from archive JSONL, sha pinned | Dice table construction |
| Recorded dice table, 1,419,264 bytes, sha fdd6ad7f...910d5 | RECORDED | Archive wide | world/recorded_dice.py, scripts/zeref_appetite_loop.py | Yes from archive; table file itself is not on main (PR 1034 open), so it was not rehashed in this verification | Appetite loop spark draw when a verified table is passed; live Onyxx workflow passes no table, so its draw records missing, never invented |
| qrec reply dice | RECORDED | dbp2818ou4as73cstj5g and dbffvhvgdj9s73bbj940 | evidence/zeref-qrec-001/quantum-record.json, beastbox/qrec_sampler.py | Yes, record seed recomputed | Browser chat sampling, inference only, pin and gates untouched |
| Spark loop, rigetti.sim.qvm, 256 shots per tick | SIMULATED | Per tick, tick 78798 job 1a3e9dce-fb49-11f1-8000-7c1e528671e8 | zeref-spark branch zeref/latest.json, scripts/zeref_spark_loop.py | Yes, counts and counts sha published | Routing quantum band, diary QVM receipt bridge, next tick angles |
| Diary QVM receipt bridge | SIMULATED | Per diary tick | scripts/zeref_qvm_receipt_bridge.py | Yes, diary hash chain verified before extraction | Onyxx CNS quantum role provenance |
| Rigetti QVM stimulus, 512 shots, counts 00:241 11:271 | SIMULATED | dc9a1e78-c423-11f1-ae67-e4fade257188 | apps/beastbox-cloud/public/spark/azure-rigetti-qvm-20261009.json | Yes, counts sum to shots | Recorded stimulus library |
| Rigetti QVM triplets, 24 jobs, 2,048 simulated shot cap | SIMULATED | Per batch | apps/beastbox-cloud/public/spark/rigetti-qvm-sim.json | Yes, counts per batch | God core experiments QVM cohort, labelled simulator |
| Azure Quantum readonly preflight | UNVERIFIED capacity, connectivity only | None, jobs_submitted 0 | scripts/azure_quantum_readonly_preflight.py | Receipt schema only | Target inventory, no job, no billing claim |
| Azure Quantum free target matrix | UNVERIFIED | None | PR 1119, open, not on main | No | None yet |
| Quantum beast bridge | SIMULATED and recorded inputs | None new | .github/workflows/quantum-beast-bridge.yml, packages/quantum-beast/ | Tests | Pull request path checks only |
| IBM phase roundtrip submit path | RECORDED when run with confirm | Per submission | beastbox/quantum.py | Majority decode from counts | Host side only, confirm=True required, simulator backends rejected |
| Muse signal traits | SIMULATED | None | apps/beastbox-cloud/lib/companion/spark/signal.mjs, mode simulated | Yes, deterministic profiles | Spark companion traits, not a measurement |
| HER54 oscillator | SIMULATED local numerical | None, hardware_jobs_submitted 0 | world/her54_oscillator.py, evidence/her54/phase0-baseline.json | Yes, energy formula recomputed | Onyxx cycle condition54 feedback into CNS |
| Spark sensor recurrence | SIMULATED local numerical | None | world/spark_sensor.py | Yes, deterministic | Onyxx cycle, sensorium bridge blend |

## God core and CNS roles

God core has two live forms. The browser god core
(docs/GOD_CORE_BEHAVIOR_V1.md) is a bounded classical state machine
over the existing Beast session, seven actions, simulated behavior
drives, no second identity. The respark god core
(beastbox/god_core_respark.py) restarts the Spark map
N = sin(PN + b) at rho(P) = 1 from heartbeat genesis bb-deada969
plus heart seed v15. Seed derivation recomputed:
sha256 of the derivation string gives seed 234704578. The 54D run is
a truncation of the infinite dimensional form, labelled as such,
hypothesis per section 11.7.

CNS roles (beastbox/cns.py), consumed by beastbox/runtime.py per
turn and by scripts/zeref_onyxx_layer.py per Onyxx cycle:

| Role | Computes | Consumed by | Honest status |
|---|---|---|---|
| Quantum | Records spark presence, dimension, provenance, and now drive_applied plus drive_class | Runtime receipt, Onyxx receipt | Bookkeeping in the conditioning path: the spark is recorded, not applied to dyn12. Applied only when no conditioning vector is present |
| Dark matter | Lorenz attractor step, deterministic control drive fallback | CNS dyn12 when no drive, labelled control-lorenz | Real computation, control not measurement |
| Emeth | Capsule hash presence, evidence count | Receipt | Bookkeeping only |
| Plasticity | Trust scalar, plus or minus 0.01 by evidence presence, clamped | Receipt, signals plasticity_trust | Real but minimal; Hebbian plasticity itself lives in the appetite loop |
| Awareness | Mission id, step, pending count, conditioning hash | Receipt | Bookkeeping only |
| Daemons | Empty list | Receipt | Decorative: no background workers are registered in the CNS. Heartbeat jobs live in the runtime, not here |
| Surgeon | Now checks dyn12 length, finiteness, unit bound and reports faults | Receipt | Was unconditional healthy True; fixed in this change to check what it can see |

## Seed paths into sensors, HER54, and Spark

1. Rigetti spark counts to sensors: zeref-spark branch latest.json
   to beastbox/spark_feed.py spark_source to beastbox/routing.py
   rigetti_source. Quantum band is D8 odd_parity plus 42D band 0
   (p_bit0, p_bit1, odd_parity, entropy, zz_correlation, shots_log),
   freshness window 900 seconds, label Rigetti SIMULATED. Live
   routing is opt-in (BEASTBOX_LIVE_ROUTING=on) in
   beastbox/live_routing.py. tick_condition54 routes one tick into
   condition54 with every other slot masked to 0.0 and receipted.
2. Diary QVM counts to CNS: diary hash chain to
   scripts/zeref_qvm_receipt_bridge.py features
   [p0, p1, p2, odd, entropy] to Onyxx run_cns_bridge. Verified
   simulated provenance is required. In this path a conditioning
   vector is also present, so the features are recorded in the
   quantum role and do not drive dyn12. That is now receipted as
   drive_applied false instead of implied consumption.
3. Recorded IBM seeds to dice: heart seed v15 plus spark seed
   outcomes hashes to beastbox/qrec_sampler.py record seed to reply
   sampling. Inference only.
4. Recorded archive shots to appetite spark: QC67 parity bits to
   dice table to scripts/zeref_appetite_loop.py draw_spark,
   MSB-first, sha verified table only. No table means the draw is
   recorded missing.
5. Heart seed v15 to god core: 0.8440 scales the leading direction
   at weight 0.25 as the respark bias b. Recorded seed, classical
   computation after that.
6. Sensors to HER54 to CNS: appetite condition54 to
   world/spark_sensor.py recurrence to world/her54_oscillator.py
   eight entity step to clamped 12D projection to CNS conditioning
   vector, per Onyxx cycle. HER54 receipt carries energy_measured,
   energy_deterministic, entropy54, input and output hashes,
   simulated true, hardware_jobs_submitted 0.
7. Spark loop self feed: tick N counts set tick N+1 angles in
   scripts/zeref_spark_loop.py. Tick 0 was seeded from recorded IBM
   job db4q484vf2bc73cuuuag on ibm_fez. Every later tick is Rigetti
   simulated, and a failed tick writes a failed entry with no
   invented counts.

Live receipts at verification: spark loop tick 78798, status ok,
simulated true, target rigetti.sim.qvm, at 2026-12-19T03:11:33Z,
counts 000:202 001:11 011:8 110:1 111:34, counts sha
233613ad...e481 recomputed and matching. The loop runs were in
progress at verification; the published latest receipt was about
ten hours old, so freshness is not claimed beyond the receipt.
Onyxx layer runs on 2026-12-19 completed success, most recent
50532385736. CHSH daily IBM runs failed on 2026-12-18 and
2026-12-19; that break is named here, not hidden, and no new live
job was submitted to paper over it.

## Recomputation results

All recomputed first hand from repo files, 2026-12-19:

- Heart v15: per pair wins sum 20257, rounds 24000, win rate
  0.8440416666666667, standard error 0.002341966157573075, sigma
  above classical bound 40.155006665049285. All match the receipt.
  Classical control wins 18017 match.
- Heart v14: wins 20275, win rate 0.8447916666666667, stronger
  than v15. Match.
- Spark seed: wins 6656 of 8000, win rate 0.832. Match.
- CHSH game latest: wins recomputed from published outcomes and
  questions, 831 of 1024. Match.
- qrec: both source file sha256 values match, record seed
  b9d53464...bb18 recomputed and matching, 32000 measured IBM
  rounds, other 0.
- Rigetti stimulus: counts sum 512 equals shots.
- Spark tick 78798: counts sum 256, canonical counts sha256
  recomputed 233613ad02768ca7456e4ed876c636cf66a54ddf67b37e3c561372798441e481,
  matching the receipt. Features p = [0.13671875, 0.16796875,
  0.20703125], odd parity 0.17578125, entropy 0.3463721303080933.
- HER54: burn in 2000 steps plus one step, energy_measured
  1.6536526750582092, recomputed from x12 and x42 by
  0.5 * (mean(x12^2) + mean(x42^2)), exact match. Entropy54
  3.461347588638466, condition54 length 54.
- God core seed: 234704578 from the recorded derivation string.
- Dice constants: 11,354,112 bits is 1,419,264 bytes, shuffle
  multiplier 1,000,003 is coprime to modulus 11,354,129.

## Breaks found and fixed in this change

1. God core dice bit order. beastbox/god_core_respark.py read the
   recorded dice table LSB-first while world/recorded_dice.py packs
   MSB-first and scripts/zeref_appetite_loop.py draw_spark reads
   MSB-first. Same table, same position, different recorded shot
   bit. Fixed to MSB-first, test updated from low bit to first
   packed bit.
2. CNS quantum consumption claim. With a conditioning vector
   present, an attached QVM spark was recorded but never applied to
   dyn12, while surrounding text implied consumption. The quantum
   role now receipts drive_applied and drive_class so the record
   says exactly what happened. Drive math is unchanged.
3. CNS surgeon asserted healthy unconditionally. It now checks
   dyn12 length, finiteness, and unit bound and reports faults.

Named, not fixed here: daemons role is decorative (empty list, no
registered workers); emeth and awareness roles are bookkeeping;
CHSH daily IBM workflow is failing; dice table file is not on main
(PR 1034 open) so appetite draws in the live Onyxx workflow record
missing; spark latest receipt freshness lags the running loop.

## Bounds

Nothing here proves consciousness, quantum advantage, entanglement,
or a live quantum connection. Recorded IBM outcomes are historical
measurement records used as seeds. Rigetti counts are simulator
counts. HER54 and Spark are classical numerical recurrences. The
pin stays 50,864 and no gate was touched.
