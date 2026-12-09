from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from beastbox.state_family import StateFamily
from beastbox.quantum_providers.observation import build_observation
from beastbox.quantum_providers.zeref_bridge import _canonical, _sha256, append_git_memory_record, apply_observation_to_zeref

ROUNDTRIP_SCHEMA = "cosmos-provider-roundtrip-v1"

PROVIDER_PROFILES = {
    "pasqal": {
        "backend_family": "neutral-atom",
        "translation_target": "pulser-sequence-plan",
        "translation_status": "profile-manifest-only",
        "reference": "https://docs.pasqal.com/cloud/quick-start/",
    },
    "quantinuum": {
        "backend_family": "trapped-ion",
        "translation_target": "tket-circuit-plan",
        "translation_status": "profile-manifest-only",
        "reference": "https://docs.quantinuum.com/nexus/",
    },
    "rigetti": {
        "backend_family": "superconducting",
        "translation_target": "quil-program-plan",
        "translation_status": "profile-manifest-only",
        "reference": "https://docs.rigetti.com/",
    },
}


def _softmax4(values: Sequence[float]) -> list[float]:
    logits = [max(-20.0, min(20.0, float(value) * 2.0)) for value in values[:4]]
    exps = [math.exp(value - max(logits)) for value in logits]
    total = sum(exps)
    return [value / total for value in exps]


def _counts_from_vector(vector12: Sequence[float], shots: int) -> dict[str, int]:
    probabilities = _softmax4(vector12)
    raw = [int(math.floor(value * shots)) for value in probabilities]
    remainder = shots - sum(raw)
    order = sorted(range(4), key=lambda index: (probabilities[index] * shots - raw[index], -index), reverse=True)
    for index in order[:remainder]:
        raw[index] += 1
    return {state: count for state, count in zip(("00", "01", "10", "11"), raw)}


def translate_observation(provider: str, vector12: Sequence[float]) -> dict[str, Any]:
    """Create a provider-specific translation manifest, not executable provider code."""
    if provider not in PROVIDER_PROFILES:
        raise ValueError("unsupported provider")
    if len(vector12) != 12 or any(not math.isfinite(float(value)) or not -1.0 <= float(value) <= 1.0 for value in vector12):
        raise ValueError("translation input must be 12 finite values in [-1, 1]")
    profile = dict(PROVIDER_PROFILES[provider])
    payload = {
        "schema": "cosmos-provider-translation-manifest-v1",
        "provider": provider,
        "backend_family": profile["backend_family"],
        "target_dialect": profile["translation_target"],
        "translation_status": profile["translation_status"],
        "input_vector12_sha256": _sha256([float(value) for value in vector12]),
        "semantic_payload": {
            "measurement_register": 2,
            "measurement_basis": ["00", "01", "10", "11"],
            "input_feature_count": 12,
            "shots_requested": 256,
        },
        "reference": profile["reference"],
        "execution_boundary": "manifest-only-no-provider-sdk-no-cloud-job",
    }
    return {**payload, "translation_sha256": _sha256(payload)}


def run_offline_roundtrip(
    *,
    initial_vector12: Sequence[float],
    ledger_path: str | Path,
    providers: Sequence[str] = ("pasqal", "quantinuum", "rigetti"),
    shots: int = 256,
) -> dict[str, Any]:
    """Run the complete local simulation cycle and append verified records to a separate ledger."""
    if len(initial_vector12) != 12 or any(not math.isfinite(float(value)) or not -1.0 <= float(value) <= 1.0 for value in initial_vector12):
        raise ValueError("initial_vector12 must contain 12 finite values in [-1, 1]")
    if not providers or len(set(providers)) != len(providers):
        raise ValueError("providers must be a non-empty sequence without duplicates")
    if any(provider not in PROVIDER_PROFILES for provider in providers):
        raise ValueError("unsupported provider in roundtrip")
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= 1_000_000:
        raise ValueError("shots must be in [1, 1000000]")

    family = StateFamily()
    current = [float(value) for value in initial_vector12]
    hops = []
    for index, provider in enumerate(providers, start=1):
        translation = translate_observation(provider, current)
        counts = _counts_from_vector(current, shots)
        receipt = build_observation(
            provider=provider,
            source_class="simulator",
            backend=f"local.{PROVIDER_PROFILES[provider]['backend_family']}.simulator",
            native_job_id=f"offline-{provider}-{index:04d}",
            circuit_sha256=translation["translation_sha256"],
            shots=shots,
            counts=counts,
        )
        bridge = apply_observation_to_zeref(receipt, family, sequence=index)
        bridge_payload = {key: value for key, value in bridge.items() if key != "record_sha256"}
        bridge_payload["translation_manifest"] = translation
        bridge_payload["execution_mode"] = "local-deterministic-simulator"
        bridge_payload["hop_index"] = index
        bridge_payload["next_input_vector12_sha256"] = _sha256(bridge["dyn12"])
        bridge_record = {**bridge_payload, "record_sha256": _sha256(bridge_payload)}
        ledger_receipt = append_git_memory_record(ledger_path, bridge_record)
        hops.append({
            "hop_index": index,
            "provider": provider,
            "backend_family": PROVIDER_PROFILES[provider]["backend_family"],
            "translation_target": translation["target_dialect"],
            "translation_sha256": translation["translation_sha256"],
            "observation_receipt_sha256": receipt["receipt_sha256"],
            "state_sha256": bridge["state_sha256"],
            "ledger_record_sha256": ledger_receipt["record_sha256"],
            "source_class": "simulator",
            "execution_mode": "local-deterministic-simulator",
        })
        current = list(bridge["dyn12"])

    payload = {
        "schema": ROUNDTRIP_SCHEMA,
        "execution_mode": "local-deterministic-simulator",
        "provider_order": list(providers),
        "shots_per_hop": shots,
        "hop_count": len(hops),
        "final_state_step": family.step,
        "final_dyn12_sha256": _sha256(family.dyn12),
        "final_dyn42_sha256": _sha256(family.dyn42),
        "final_dyn54_sha256": _sha256(family.dyn54),
        "dimension_invariant": len(family.dyn12) == 12 and len(family.dyn42) == 42 and len(family.dyn54) == 54 and family.dyn54 == family.dyn12 + family.dyn42,
        "claims": {
            "provider_sdk_calls": False,
            "cloud_jobs_submitted": False,
            "hardware_execution_proven": False,
            "cross_provider_hardware_transfer_proven": False,
            "adaptive_learning_proven": False,
            "quantum_advantage_proven": False,
        },
        "hops": hops,
    }
    return {**payload, "roundtrip_sha256": _sha256(payload)}
