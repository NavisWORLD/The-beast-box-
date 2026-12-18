"""Deterministic on-demand weight generation and bounded layer streaming.

This is an experimental parameter source, not a loader for arbitrary pretrained
weights. It stores a seed and generation contract, not a dense parameter table.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Iterator

SCHEMA = "beastbox-atomic-weights/v1"
SUPPORTED_BITS = (1, 2, 4, 8, 16)


@dataclass(frozen=True, slots=True)
class LayerSpec:
    name: str
    rows: int
    columns: int
    scale: float = 1.0
    bits: int = 16

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.name, str):
            raise ValueError("layer name must be a non-empty string")
        if type(self.rows) is not int or self.rows < 1:
            raise ValueError("rows must be a positive integer")
        if type(self.columns) is not int or self.columns < 1:
            raise ValueError("columns must be a positive integer")
        if not isinstance(self.scale, (int, float)) or not math.isfinite(self.scale) or self.scale <= 0:
            raise ValueError("scale must be finite and positive")
        if type(self.bits) is not int or self.bits not in SUPPORTED_BITS:
            raise ValueError(f"bits must be one of {SUPPORTED_BITS}")

    @property
    def weight_count(self) -> int:
        return self.rows * self.columns


class AtomicWeightGenerator:
    """Stateless, reproducible indexed weights generated from a finite seed."""

    def __init__(self, seed: bytes | str, *, algorithm: str = "blake2b-indexed-v1") -> None:
        if isinstance(seed, str):
            seed = seed.encode("utf-8")
        if not isinstance(seed, bytes) or not seed:
            raise ValueError("seed must be non-empty bytes or text")
        if algorithm != "blake2b-indexed-v1":
            raise ValueError("unsupported generation algorithm")
        self._key = hashlib.sha256(b"BEASTBOX:ATOMIC:SEED:v1\0" + seed).digest()
        self.algorithm = algorithm

    def _bits(self, layer: str, row: int, column: int) -> int:
        if not layer or type(row) is not int or type(column) is not int or row < 0 or column < 0:
            raise ValueError("layer and non-negative integer indices are required")
        message = (
            b"BEASTBOX:ATOMIC:WEIGHT:v1\0"
            + layer.encode("utf-8") + b"\0"
            + row.to_bytes(16, "big") + column.to_bytes(16, "big")
        )
        return int.from_bytes(hashlib.blake2b(message, key=self._key, digest_size=8).digest(), "big")

    def weight_at(self, spec: LayerSpec, row: int, column: int) -> float:
        if not isinstance(spec, LayerSpec):
            raise TypeError("spec must be a LayerSpec")
        if type(row) is not int or type(column) is not int or row < 0 or row >= spec.rows or column < 0 or column >= spec.columns:
            raise IndexError("weight index outside layer shape")
        value = self._bits(spec.name, row, column)
        levels = (1 << spec.bits) - 1
        if spec.bits == 1:
            return spec.scale if value & 1 else -spec.scale
        quantized = value % (levels + 1)
        return (2.0 * quantized / levels - 1.0) * spec.scale

    def iter_chunks(
        self, spec: LayerSpec, *, chunk_weights: int = 4096,
        start: int = 0, stop: int | None = None,
    ) -> Iterator[tuple[int, tuple[float, ...]]]:
        """Yield flat-indexed bounded chunks without allocating a dense layer."""
        if type(chunk_weights) is not int or chunk_weights < 1:
            raise ValueError("chunk_weights must be a positive integer")
        if stop is None:
            stop = spec.weight_count
        if type(start) is not int or type(stop) is not int or start < 0 or stop < start or stop > spec.weight_count:
            raise ValueError("invalid flat weight range")
        for chunk_start in range(start, stop, chunk_weights):
            chunk_stop = min(stop, chunk_start + chunk_weights)
            values = []
            for flat_index in range(chunk_start, chunk_stop):
                row, column = divmod(flat_index, spec.columns)
                values.append(self.weight_at(spec, row, column))
            yield chunk_start, tuple(values)

    def manifest(self, specs: tuple[LayerSpec, ...]) -> dict[str, object]:
        names = [spec.name for spec in specs]
        if len(names) != len(set(names)):
            raise ValueError("layer names must be unique")
        return {
            "schema": SCHEMA,
            "algorithm": self.algorithm,
            "seed_sha256": hashlib.sha256(self._key).hexdigest(),
            "layers": [
                {"name": spec.name, "rows": spec.rows, "columns": spec.columns,
                 "bits": spec.bits, "scale": spec.scale, "weight_count": spec.weight_count}
                for spec in specs
            ],
        }
