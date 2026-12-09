from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Mapping

SCHEMA = "cosmos-quantum-observation-v1"
TRANSFORM = "cosmos-q4-to-dyn12-v1"
PROVIDERS = frozenset({"pasqal", "quantinuum", "rigetti"})
SOURCE_CLASSES = frozenset({"hardware", "simulator"})
BASIS = ("00", "01", "10", "11")
_LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,256}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_SECRET_KEYS = frozenset({"token", "password", "secret", "credential", "api_key", "access_key"})


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _label(value: Any, field: str) -> str:
    if not isinstance(value, str) or _LABEL.fullmatch(value) is None:
        raise ValueError(f"invalid {field}")
    return value


def _reject_secret_keys(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in _SECRET_KEYS:
                raise ValueError(f"secret-like field is forbidden: {key}")
            _reject_secret_keys(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _reject_secret_keys(child)


def _probabilities(counts: Mapping[str, Any], shots: int) -> dict[str, float]:
    if not isinstance(counts, Mapping) or not counts or set(counts) - set(BASIS):
        raise ValueError("counts must contain only the four two-bit basis states")
    clean: dict[str, int] = {}
    for state, raw in counts.items():
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            raise ValueError("counts must be non-negative integers")
        clean[state] = raw
    if sum(clean.values()) != shots:
        raise ValueError("counts must sum exactly to shots")
    return {state: clean.get(state, 0) / shots for state in BASIS}


def _vector12(probabilities: Mapping[str, float]) -> list[float]:
    """Map the observed four-outcome distribution to 12 bounded statistics.

    The final four channels are moments of the ordered computational-basis
    outcome index. They are measurement-derived, not provider/provenance hashes.
    """
    p00, p01, p10, p11 = (probabilities[key] for key in BASIS)
    vector = [
        2.0 * p00 - 1.0,
        2.0 * p01 - 1.0,
        2.0 * p10 - 1.0,
        2.0 * p11 - 1.0,
        (p00 + p01) - (p10 + p11),
        (p00 + p10) - (p01 + p11),
        (p00 + p11) - (p01 + p10),
        1.0 - 2.0 * sum(p * p for p in (p00, p01, p10, p11)),
    ]
    outcomes = (-1.0, -1.0 / 3.0, 1.0 / 3.0, 1.0)
    moments = [sum(probabilities[state] * (outcomes[i] ** order)
                   for i, state in enumerate(BASIS)) for order in (1, 2, 3, 4)]
    vector.extend((moments[0], 2.0 * moments[1] - 1.0,
                   moments[2], 2.0 * moments[3] - 1.0))
    return [max(-1.0, min(1.0, float(value))) for value in vector]


def build_observation(
    *,
    provider: str,
    source_class: str,
    backend: str,
    native_job_id: str,
    circuit_sha256: str,
    shots: int,
    counts: Mapping[str, Any],
) -> dict[str, Any]:
    """Normalize an already-retrieved provider result. This function submits no jobs."""
    _reject_secret_keys(counts)
    if provider not in PROVIDERS:
        raise ValueError("unsupported provider")
    if source_class not in SOURCE_CLASSES:
        raise ValueError("source_class must be hardware or simulator")
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= 1_000_000:
        raise ValueError("shots must be an integer in [1, 1000000]")
    if not isinstance(circuit_sha256, str) or _SHA256.fullmatch(circuit_sha256) is None:
        raise ValueError("invalid circuit_sha256")
    metadata = {
        "provider": provider,
        "source_class": source_class,
        "backend": _label(backend, "backend"),
        "native_job_id": _label(native_job_id, "native_job_id"),
        "circuit_sha256": circuit_sha256,
    }
    probabilities = _probabilities(counts, shots)
    clean_counts = {state: int(counts[state]) for state in BASIS if state in counts}
    vector = _vector12(probabilities)
    payload = {
        "schema": SCHEMA,
        "transform": TRANSFORM,
        "provider": metadata,
        "result_kind": "observed-counts",
        "shots": shots,
        "counts": clean_counts,
        "probabilities": probabilities,
        "vector12": vector,
        "claim_boundary": {
            "quantum_advantage_established": False,
            "cross_provider_learning_established": False,
            "runtime_authority_transferred": False,
        },
    }
    return {**payload, "receipt_sha256": _sha256(payload)}


def verify_observation(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the receipt hash and the deterministic counts-to-vector transform."""
    if not isinstance(receipt, Mapping):
        raise ValueError("receipt must be an object")
    _reject_secret_keys(receipt)
    if receipt.get("schema") != SCHEMA or receipt.get("transform") != TRANSFORM:
        raise ValueError("unsupported observation schema or transform")
    expected_keys = {
        "schema", "transform", "provider", "result_kind", "shots", "counts",
        "probabilities", "vector12", "claim_boundary", "receipt_sha256",
    }
    if set(receipt) != expected_keys:
        raise ValueError("unexpected observation fields")
    payload = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    digest = receipt.get("receipt_sha256")
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None or _sha256(payload) != digest:
        raise ValueError("observation receipt SHA-256 mismatch")
    provider = receipt["provider"]
    if not isinstance(provider, Mapping) or set(provider) != {
        "provider", "source_class", "backend", "native_job_id", "circuit_sha256"
    }:
        raise ValueError("invalid provider metadata")
    if provider.get("provider") not in PROVIDERS:
        raise ValueError("invalid provider identity")
    if provider.get("source_class") not in SOURCE_CLASSES:
        raise ValueError("invalid source class")
    _label(provider.get("backend"), "backend")
    _label(provider.get("native_job_id"), "native_job_id")
    if not isinstance(provider.get("circuit_sha256"), str) or _SHA256.fullmatch(provider["circuit_sha256"]) is None:
        raise ValueError("invalid circuit_sha256")
    shots = receipt["shots"]
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= 1_000_000:
        raise ValueError("invalid shots")
    probabilities = _probabilities(receipt["counts"], shots)
    if probabilities != receipt["probabilities"]:
        raise ValueError("probabilities do not match observed counts")
    expected_vector = _vector12(probabilities)
    vector = receipt["vector12"]
    if not isinstance(vector, list) or len(vector) != 12:
        raise ValueError("vector12 must contain exactly 12 values")
    if any(
        isinstance(actual, bool)
        or not isinstance(actual, (int, float))
        or not math.isfinite(float(actual))
        or not math.isclose(float(actual), expected, rel_tol=0.0, abs_tol=1e-12)
        for actual, expected in zip(vector, expected_vector)
    ):
        raise ValueError("vector12 does not match the deterministic transform")
    if receipt["result_kind"] != "observed-counts":
        raise ValueError("unsupported result kind")
    return {"valid": True, "receipt_sha256": digest, "provider": dict(provider), "shots": shots}
