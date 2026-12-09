# COSMOS multi-provider observation and Zeref bridge

## Verified offline bridge

The optional bridge in `beastbox/quantum_providers/zeref_bridge.py` validates an observation receipt and applies its 12-value measurement feature vector to a caller-owned `StateFamily`. It checks the existing 12D, 42D, and 54D state dimensions and the exact concatenation invariant `dyn54 = dyn12 + dyn42`. It does not import or invoke the canonical Zeref runtime.

The bridge can append a separate JSONL simulated Git-memory ledger. Each record is SHA-256 sealed and chained to the previous record. This is a separate experiment ledger, not the canonical Zeref memory store.

## Three-provider roundtrip harness

`beastbox/quantum_providers/roundtrip.py` implements a deterministic local roundtrip across Pasqal, Quantinuum, and Rigetti profiles. Each hop:
1. Creates a provider-specific translation manifest.
2. Generates deterministic local simulator counts from the previous 12-value feature vector.
3. Builds and verifies a provider observation receipt.
4. Applies the observation to the caller-owned state family.
5. Appends a hash-chained record to the separate simulated Git-memory ledger.
6. Passes the resulting 12D state vector to the next provider profile.

The provider profiles identify the relevant native software ecosystems: Pulser for Pasqal neutral atoms, TKET/Nexus for Quantinuum, and Quil/QCS for Rigetti. These are translation manifests only. They are not executable native circuits or SDK transports.

## What the roundtrip proves

The offline tests can verify per-provider profile selection, state-vector handoff, receipt integrity, the 12D + 42D = 54D invariant, and append-only memory-chain integrity across all three hops.

## What it does not prove

The roundtrip does not authenticate with provider accounts, call provider SDKs, submit cloud jobs, access QPUs or emulators, or independently verify hardware provenance. All generated results are explicitly labeled local deterministic simulator output. No paid services are invoked. No existing loops, equations, canonical memory, credentials, subscriptions, or deployments are modified.

## Official provider documentation

- Pasqal Cloud uses `pasqal-cloud` and Pulser for neutral-atom workflows: https://docs.pasqal.com/cloud/quick-start/
- Quantinuum Nexus uses the `qnexus` Python client and TKET workflows: https://docs.quantinuum.com/nexus/
- Rigetti QCS uses the Quil SDK, including pyQuil, quilc, and QVM: https://docs.rigetti.com/

## Finish-line gates 4 and 5

Gate 4 validates the execution target before the offline roundtrip starts. Only the exact `local-deterministic-simulator` target is accepted. Azure, paid provider, cloud, and QPU target strings are rejected. Every resulting receipt explicitly reports `gate4_paid_and_azure_blocked: true` and `live_cloud_qpu_claimed: false`.

Gate 5 maps each bounded coordinate of the current 54D state to `theta = asin(x)` and reconstructs it with `sin(theta)`. Every stage records the theta hash and L2 reconstruction residual, and the contract requires residual below `1e-12`. This is a numerical encoding and inversion test only. It does not execute physical single-qubit rotations or claim a quantum circuit ran.

## Finish-line gate 6: isolated experimental retrieval

`beastbox/quantum_providers/experimental_memory.py` implements a separate append-only JSONL ledger. Each turn stores the primary reply, a caller-supplied observer reflection, the 54D state hash, a previous-entry hash, and its own entry hash. Retrieval verifies the entire chain before ranking prior turns by lexical overlap and exact `c54_hash` match.

The module has no adapter to the canonical IndexedDB session store, marks canonical reads and writes false in each receipt, and rejects a ledger path named `zeref_session_context_v1`. The receipt's `canonical_untouched` value identifies the protected lineage; it is not evidence that a browser IndexedDB database was frozen or inspected.

The observer reflection is caller-supplied. This test proves isolated storage, integrity, and retrieval, not a live second-model inference call or autonomous model-to-model learning.
