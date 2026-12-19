# BEAST BOX Atomic Computing

## Purpose

Atomic Computing adds deterministic, on-demand parameter generation and bounded layer streaming. It complements Token Infinity rather than replacing it. It is an experimental parameter source for generated structured models, not a compressor for arbitrary pretrained weights.

## Three resource walls

1. Context: Token Infinity stores compositional byte sequences in a shared DAG and expands only bounded ranges. Expanded bytes still pass through the existing tokenizer before inference.
2. Residency: quantization and bounded chunk streaming limit how much parameter data must be resident. Paging and mixture-of-experts are runtime integration strategies; this module does not yet implement disk paging, GPU kernels, or expert routing.
3. Parameter representation: AtomicWeightGenerator derives a weight from a seed, layer name, row, column, and versioned algorithm. It stores no dense weight table. A single indexed lookup does not allocate memory proportional to the declared layer dimensions.

## Exact contract

For a fixed seed, algorithm version, layer name, row, and column, the generator returns the same quantized floating-point value. Supported bit widths are 1, 2, 4, 8, and 16. The seed is not included in the public manifest; only its SHA-256 fingerprint is recorded.

The implementation uses a keyed BLAKE2b digest as a deterministic pseudorandom function. This is a reproducible generator, not a learned parameter file and not a cryptographic proof that a useful model has been trained.

The iter_chunks method generates a bounded flat-index range and yields at most chunk_weights values per chunk. Full-layer generation still requires O(rows * columns) computation and output bandwidth. A full forward pass still costs according to the architecture and active weights.

## What this proves and does not prove

- It demonstrates dimension-independent indexed access: the same coordinate can be requested from layer specifications with different declared shapes, without allocating the dense matrix.
- It demonstrates deterministic reproducibility for the same seed and generation contract.
- It demonstrates bounded chunk output for streaming consumers.
- It does not demonstrate that an entire million-dimensional model runs quickly, fits in a device, or has useful learned behavior.
- It cannot reconstruct arbitrary pretrained weights from a short seed. Such weights contain information that must be represented somewhere.
- The reported 1,000-weight / approximately 2 ms measurement is treated as a hypothesis to reproduce, not a guaranteed result. Run the benchmark on declared hardware and compare repeated measurements.
- HER54's bounded recurrence can generate a continuing sequence of fixed-dimensional states. It does not, by itself, prove an infinite-dimensional vector space or lossless retention of an unbounded information stream.

## Integration boundaries

This change is additive. It does not alter Zeref's canonical identity, RAWRPHOS tokenizer, embeddings, pinned weights, checkpoints, diary, live Talk frontend, or production inference path. Atomic node references and generated parameters are not tokenizer IDs. Production integration requires a separately reviewed adapter, optimizer/update persistence, checkpoint lineage, and cross-device verification.

## Validation

Run:

    python -m pytest tests/test_atomic_compute.py -q
    python scripts/bench_atomic_compute.py --dimensions 54 4096 1000000 --samples 1000

The benchmark reports elapsed time, peak traced Python allocation, checksum, and the dense float32 storage that would be required if the full matrix were materialized. It deliberately has no brittle speed assertion.
