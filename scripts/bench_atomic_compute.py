"""Reproducible indexed-generation benchmark; no performance threshold is assumed."""
from __future__ import annotations

import argparse
import json
import platform
import time
import tracemalloc

from beastbox.atomic_compute import AtomicWeightGenerator, LayerSpec


def run(dimensions: list[int], samples: int) -> dict[str, object]:
    generator = AtomicWeightGenerator("beastbox-atomic-benchmark-seed")
    results = []
    for dimension in dimensions:
        spec = LayerSpec(f"dimension-{dimension}", dimension, dimension, bits=16)
        tracemalloc.start()
        started = time.perf_counter()
        checksum = 0.0
        for index in range(samples):
            row = (index * 104729) % dimension
            column = (index * 13007) % dimension
            checksum += generator.weight_at(spec, row, column)
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        results.append({
            "dimension": dimension, "declared_weights": spec.weight_count,
            "generated_samples": samples, "elapsed_seconds": elapsed,
            "microseconds_per_weight": elapsed * 1_000_000 / samples,
            "tracemalloc_peak_bytes": peak, "checksum": checksum,
            "dense_float32_bytes_if_materialized": spec.weight_count * 4,
        })
    return {
        "schema": "beastbox-atomic-benchmark/v1",
        "python": platform.python_version(), "platform": platform.platform(),
        "algorithm": generator.algorithm, "results": results,
        "interpretation": (
            "Indexed sample generation only. This does not benchmark a full forward pass, "
            "training, disk paging, or full-layer materialization."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dimensions", nargs="+", type=int, default=[54, 4096, 1_000_000])
    parser.add_argument("--samples", type=int, default=1000)
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.samples < 1 or any(dimension < 1 for dimension in args.dimensions):
        parser.error("dimensions and samples must be positive")
    payload = json.dumps(run(args.dimensions, args.samples), indent=2, sort_keys=True)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(payload + "\\n")
    print(payload)


if __name__ == "__main__":
    main()
