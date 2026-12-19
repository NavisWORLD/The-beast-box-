# COSMOS multi-provider observation contract v1

## Purpose

This is an additive, offline normalization boundary for Pasqal, Quantinuum, and Rigetti results. It does not alter HER54, Zeref routing, existing quantum control, Azure configuration, subscriptions, deployment workflows, or memory.

The module accepts a result that has already been retrieved by an authorized provider-specific transport. It does not authenticate, submit jobs, poll jobs, retrieve results, access credentials, write cloud storage, or activate itself in the runtime.

## Current scope

- Provider identity is one of `pasqal`, `quantinuum`, or `rigetti`.
- Provenance distinguishes `hardware` from `simulator`.
- A transport supplies a bounded two-bit count map for `00`, `01`, `10`, and `11`.
- Counts must sum exactly to the declared shot count.
- The normalizer creates four probabilities and a deterministic 12-value vector: four signed outcome channels, three pairwise marginal/parity contrasts, one collision-entropy-style concentration statistic, and four moments of the ordered computational-basis outcome index.\n- All 12 channels are derived only from the observed counts. Provider names, backend labels, job IDs, and circuit hashes are provenance fields and do not inject pseudo-measurements into the state vector.
- Every receipt includes provider, backend, native job ID, circuit SHA-256, source class, and a receipt SHA-256.
- Verification recomputes the probability distribution, vector, and receipt digest.

## Explicit non-claims

This contract does not implement the provider SDK transports. In particular, it does not yet prove live Pasqal, Quantinuum, or Rigetti authentication, target availability, hardware execution, cross-provider transfer, adaptive learning, or quantum advantage.

The 12-value output is a deterministic measurement feature representation. Its final four channels are bounded first through fourth moments of the ordered basis index `00`, `01`, `10`, `11` mapped to `-1`, `-1/3`, `1/3`, `1`. These are statistics of the observed distribution, not independent observables or a native 12-dimensional quantum state. It is not a claim that the provider emitted a native 12-dimensional quantum state, nor does it replace the existing HER54 equations or 54-slot routing contract.

## Preservation boundary

The package is isolated under `beastbox/quantum_providers/` and is not imported by existing runtime modules. The tests are standalone. The workflow only runs local unit tests. No existing file is edited by this change.

## Validation

Run:

```bash
python -m unittest discover -s tests -p 'test_cosmos_quantum_provider_observation.py' -v
```

A successful test run proves only the offline normalization and receipt integrity contract. Provider transport and live end-to-end tests remain separate gates.
