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
