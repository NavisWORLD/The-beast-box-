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

## Learning and memory

- `hebbian_update_applied`: true only when the current cycle consumed a new study event and ran the Appetite Hebbian update.
- `hebb_rule`: the actual rule reported by Appetite, otherwise null.
- `weights_sha256`: hash of the post-cycle Hebbian weight matrix.
- `memory_chain_head`, `memory_chain_seq`, and `chain_verified`: exact Appetite hash-chain receipt fields.

## Quantum provenance

The QVM diary pipeline is currently a separate workflow. Until a QVM receipt is explicitly passed into and verified by the same experiment cycle, `quantum.status` must be `not_attached_to_onyxx_cycle`, `receipt_ref` must be null, and `physical_hardware_execution` must be false. This is an honest boundary, not a failed quantum experiment. A future adapter must validate the diary/QVM receipt's own hash chain, planned tick/job identity, simulator label, and result digest before attaching it.

## Non-goals and safety

This receipt does not claim consciousness, physical quantum execution, or a sensor measurement when none was supplied. It does not promote checkpoints, mutate the pinned model, or alter identity. Existing source receipts remain authoritative; this contract only links them by hashes and identifiers.
