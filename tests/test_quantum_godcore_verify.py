"""Quantum and god core verification receipts, recomputed from evidence.

Added 2026-12-19. Every number here is recomputed from files already in
the repo. No live QPU job, no network. Labels stay honest: recorded IBM
outcomes are seeds bound to job ids, Rigetti QVM is simulated, and a
quantum spark recorded beside a conditioning vector is not claimed to
have driven dyn12.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_heart_seed_v15_chsh_recomputes_from_per_pair_counts():
    doc = _load("evidence/zeref-heart-seed-v15/ibm-chsh-result-public.json")
    assert doc["job_id"] == "dbp2818ou4as73cstj5g"
    assert doc["backend"] == "ibm_marrakesh"
    assert doc["source_class"] == "RECORDED_IBM_HARDWARE"
    q = doc["quantum"]
    wins = sum(round(p["win_rate"] * p["rounds"]) for p in q["per_question_pair"].values())
    rounds = sum(p["rounds"] for p in q["per_question_pair"].values())
    assert (wins, rounds) == (20257, 24000) == (q["wins"], q["rounds"])
    win_rate = wins / rounds
    assert win_rate == q["win_rate"]
    se = math.sqrt(win_rate * (1.0 - win_rate) / rounds)
    assert abs(se - q["standard_error"]) < 1e-15
    assert abs((win_rate - 0.75) / se - q["sigma_above_classical_bound"]) < 1e-9
    # v15 is not the strongest heart seed: v14 at 0.8448 is stronger.
    v14 = _load("evidence/zeref-heart-seed-v14/ibm-chsh-result-public.json")
    assert v14["quantum"]["wins"] == 20275
    assert v14["quantum"]["win_rate"] > win_rate


def test_qrec_record_seed_recomputes_from_recorded_sources():
    record = _load("evidence/zeref-qrec-001/quantum-record.json")
    for source in record["sources"]:
        raw = (ROOT / source["file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == source["file_sha256"]
        assert source["source_class"] == "RECORDED_IBM_HARDWARE"
    seed = hashlib.sha256(
        "|".join(
            ["zeref-quantum-record-v1", record["heart_seed"]["sha256"]]
            + [s["outcomes_sha256"] for s in record["sources"]]
        ).encode("utf-8")
    ).hexdigest()
    assert seed == record["record_seed_sha256"]
    assert record["shots_by_class"]["measured_ibm_hardware"] == 32000


def test_cns_quantum_drive_accounting_is_honest():
    from beastbox.cns import CNS
    from beastbox.state import MissionState

    mission = MissionState(mission_id="verify", objective="verify")
    roles = CNS().tick(
        mission,
        {
            "conditioning_vector": [0.1] * 12,
            "quantum_spark": [0.5, 0.5, 0.5, 0.25, 0.8],
            "quantum_provenance": {"status": "attached_simulated_qvm_receipt"},
        },
    )
    # Conditioning is the drive; the spark is recorded, not applied.
    assert roles["quantum"]["spark_present"] is True
    assert roles["quantum"]["drive_applied"] is False
    assert roles["quantum"]["drive_class"] == "conditioning"
    assert set(roles) >= {
        "quantum", "dark_matter", "emeth", "plasticity",
        "awareness", "daemons", "surgeon",
    }
    # Without conditioning, spark plus audio is the drive.
    mission2 = MissionState(mission_id="verify", objective="verify")
    roles2 = CNS().tick(mission2, {"quantum_spark": [0.2, -0.1]})
    assert roles2["quantum"]["drive_applied"] is True
    assert roles2["quantum"]["drive_class"] == "packet-features"
    # No drive at all falls back to the labelled Lorenz control.
    mission3 = MissionState(mission_id="verify", objective="verify")
    roles3 = CNS().tick(mission3, {})
    assert roles3["drive_class"] == "control-lorenz"
    assert roles3["quantum"]["drive_applied"] is False


def test_cns_surgeon_checks_instead_of_asserting_health():
    from beastbox.cns import CNS
    from beastbox.state import MissionState

    mission = MissionState(mission_id="verify", objective="verify")
    roles = CNS().tick(mission, {"quantum_spark": [0.1]})
    assert roles["surgeon"]["healthy"] is True
    assert roles["surgeon"]["faults"] == []
    assert "dyn12_finite" in roles["surgeon"]["checked"]
    # Daemons has no registered background workers in the CNS itself;
    # an empty list is the honest receipt, not a hidden claim.
    assert roles["daemons"] == []


def test_god_core_dice_bit_matches_msb_first_packing():
    from beastbox.god_core_respark import draw_simulated_spark
    import beastbox.god_core_respark as gcr

    table = bytes([0b10110010, 0b01001101])
    original = gcr.TABLE_SHA256
    try:
        gcr.TABLE_SHA256 = hashlib.sha256(table).hexdigest()
        draw = draw_simulated_spark(table, seq=0)
    finally:
        gcr.TABLE_SHA256 = original
    assert draw["label"] == "RECORDED"
    assert draw["position"] == 0
    # world/recorded_dice.py table_bit and the appetite loop both read
    # MSB-first, so position 0 is the first packed bit, value 1.
    assert draw["bit"] == 1
    # No table means simulated, never recorded, never live.
    sim = draw_simulated_spark(None, seq=0)
    assert sim["label"] == "SIMULATED"


def test_her54_energy_recomputes_from_state():
    import numpy as np

    from world.her54_oscillator import HER54Engine

    engine = HER54Engine(seed=7)
    engine.burn_in(steps=200)
    snap = engine.step()
    recomputed = 0.5 * (float(np.mean(snap.x12**2)) + float(np.mean(snap.x42**2)))
    assert abs(recomputed - snap.energy_measured) < 1e-12
    assert len(snap.condition54) == 54
