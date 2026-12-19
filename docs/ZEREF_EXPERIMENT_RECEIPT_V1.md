# Zeref cross-layer experiment receipt

## Purpose

This contract correlates outputs that already exist in the Appetite, Onyxx, HER54, Spark, sensor, and memory layers. It is an additive receipt. It does not replace the Appetite ledger, the HER54 state, the diary ledger, or any model checkpoint.

## Contract identifier

`zeref-experiment-receipt/v1`

## Identity and lineage

- `experiment_id`: SHA-256 of the canonical receipt body, excluding this identifier.
- `tick`: Appetite/Onyxx cycle tick.
- `parent_experiment_id`: previous experiment receipt ID carried in the Onyxx state, or null for the first cycle.
- `study_event_id`: exact self-study ledger event ID consumed in this study cycle; null in heartbeat mode.

## Inputs

- `condition54_sha256`: hash of the exact bounded 54-value Appetite vector passed to HER54.
- `sensor_summary_sha256`: hash of the validated browser sensor summary; null if no summary was supplied.
- `sensor_channels`: only consented, validated measured channels. Empty means no measured browser channels were used.
- `spark_live_step`: source Spark step when a verified live Spark checkpoint was consumed.
- `injector_receipt_sha256`: hash from a verified injector receipt when one was consumed.

## Physics

The HER54 section references the existing local oscillator receipt: engine, execution mode, input/output vector hashes, persisted state hash, measured energy, and entropy. It must retain `simulated=true` and `hardware_jobs_submitted=0` for this local numerical integration.

## Connected Spark, HER54, and CNS execution

Each Onyxx cycle now advances the existing `world.spark_sensor.spark_tick` recurrence using the post-Hebbian 12D state and the Appetite 54D condition. Its persistent 54D Spark snapshot is stored separately as `spark_sensor_state`. The Spark-adjusted 54D vector is the exact input to the existing `world.her54_oscillator.HER54Engine`; the receipt records the Spark input/output hashes and the HER54 input hash so the handoff is verifiable.

The same Spark-adjusted 12D state drives the existing `beastbox.cns.CNS.tick` controller. All seven existing software roles are recorded: `quantum`, `dark_matter`, `emeth`, `plasticity`, `awareness`, `daemons`, and `surgeon`. The CNS controller and MissionState are persisted separately as `cns_state`, and the CNS tick advances with the Onyxx cycle tick.

Before the CNS tick, `scripts/zeref_qvm_receipt_bridge.py` verifies the complete append-only `zeref-diary` hash chain, validates the latest eligible Rigetti QVM simulator entry, checks the 256-shot count total, and recomputes the counts digest. The resulting five bounded QVM features and exact diary/job receipt reference are attached to the CNS `quantum` role. The CNS conditioning vector remains the primary 12D drive; QVM features are separately typed quantum-role evidence and are not mislabeled as hardware measurements.

## Hebbian tick receipt

The Appetite record includes a `hebbian` receipt on every cycle. In study mode it records the exact learning tick, rule, Spark rate factor, base and effective timestep, weight-delta norm, and post-update weight hash. In heartbeat mode it records `applied: false` and a null delta. The 12x12 lived Hebbian matrix remains distinct from the pinned model weights and is never promoted by this cycle.

## Learning and memory

- `hebbian_update_applied`: true only when the current cycle consumed a new study event and ran the Appetite Hebbian update.
- `hebb_rule`: the actual rule reported by Appetite, otherwise null.
- `weights_sha256`: hash of the post-cycle Hebbian weight matrix.
- `memory_chain_head`, `memory_chain_seq`, and `chain_verified`: exact Appetite hash-chain receipt fields.

## Quantum provenance

The diary and Onyxx workflows remain separately scheduled, but the Onyxx workflow now fetches the append-only diary branch and verifies it with `scripts/zeref_qvm_receipt_bridge.py` before each CNS tick. When a valid simulator result exists, `quantum.status` is `attached_simulated_qvm_receipt` and `receipt_ref`, `source_tick`, `job_id`, `target`, `shots`, and `counts_sha256` identify the exact source. `simulated` is true and `physical_hardware_execution` is false. If no eligible receipt exists, the explicit `not_attached_to_onyxx_cycle` state remains.

## Non-goals and safety

This receipt does not claim consciousness, physical quantum execution, or a sensor measurement when none was supplied. It does not promote checkpoints, mutate the pinned model, or alter identity. Existing source receipts remain authoritative; this contract only links them by hashes and identifiers.
