"""RESPARKING contract: recorded IBM measurements into the body, labelled.

Same seed + position + consumer gives the same draw; a different position
advances; labels are exact; unlabelled / UNVERIFIED / SIMULATED sources are
rejected; counters increment; no live-link wording anywhere in a receipt.
"""
import json
import math
from pathlib import Path

import pytest

from beastbox.quantum_feed import (
    NON_SOURCES, QC67_ARCHIVE, RECORDED_SOURCES, RESPARK_LABEL,
    ResparkCounter, bio12_receipt, fold_waveform, recompute_chsh,
    require_resparkable, respark, respark_bank, respark_cond54,
    source_counters, waveform_sample,
)

ROOT = Path(__file__).resolve().parents[1]


def test_registry_matches_evidence_receipts_first_hand():
    for src in RECORDED_SOURCES:
        d = json.loads((ROOT / src["file"]).read_text())
        assert d["source_class"] == "RECORDED_IBM_HARDWARE"
        assert d["backend"] == src["backend"]
        assert (d.get("job_id") or d.get("job")) == src["job_id"]
        q = d.get("quantum") or d
        for pair, (wins, rounds) in src["pairs"].items():
            rec = q["per_question_pair"][pair]
            assert rec["rounds"] == rounds
            assert round(rec["win_rate"] * rounds) == wins


def test_chsh_recomputed_from_receipts():
    by_job = {c["job_id"]: c for c in (recompute_chsh(s) for s in RECORDED_SOURCES)}
    v15 = by_job["dbp2818ou4as73cstj5g"]          # ibm_marrakesh heart seed v15
    assert (v15["wins"], v15["rounds"]) == (20257, 24000)
    assert v15["S"] == pytest.approx(2.7517, abs=1e-3) and v15["above_classical_bound"]
    spark003 = by_job["dbf655om94ac738su3ag"]     # ibm_fez final spark 003
    assert (spark003["wins"], spark003["rounds"]) == (25101, 30000)
    assert spark003["win_rate"] == pytest.approx(0.8367)
    assert spark003["S"] == pytest.approx(2.6936, abs=1e-3)
    # The Dec ibm_fez daily shape (677/1024, S=1.289) is below the bound:
    # recomputing that win rate must never read as a Bell violation.
    assert 8 * (677 / 1024) - 4 == pytest.approx(1.289, abs=1e-3)
    assert 8 * (677 / 1024) - 4 < 2.0


def test_respark_determinism_and_advance():
    a = respark("seed-a", 7, "cond54")
    assert respark("seed-a", 7, "cond54") == a          # same seed+position: same draw
    b = respark("seed-a", 8, "cond54")
    assert b["hash"] != a["hash"] and b["position"] == 8  # position advances
    assert respark("seed-b", 7, "cond54")["hash"] != a["hash"]
    assert a["label"] == RESPARK_LABEL == "RECORDED-derived/SIMULATED-respark"
    assert a["source_job_id"] in {s["job_id"] for s in RECORDED_SOURCES}
    assert a["new_hardware_measurement"] is False and a["live_qpu"] is False
    assert 0.0 <= a["uniform"] < 1.0 and a["bit"] in (0, 1)
    with pytest.raises(ValueError):
        respark("seed-a", -1, "cond54")


def test_unlabelled_and_simulated_sources_rejected():
    for bad in NON_SOURCES:
        with pytest.raises(ValueError):
            require_resparkable(bad)
    with pytest.raises(ValueError):
        require_resparkable({"job_id": "x", "backend": "ibm_fez"})  # no label at all
    with pytest.raises(ValueError):
        respark("s", 0, "cond54", sources=[{"label": "UNVERIFIED", "job_id": "x",
                                            "backend": "unknown", "pairs": {}}])


def test_cond54_vector_shape_and_masking():
    row = respark_cond54("seed-a", 3)
    vec = row["cond54"]
    assert len(vec) == 54 and all(-1.0 <= v <= 1.0 for v in vec)
    assert any(vec[12:18]) and vec[7] != 0.0            # quantum band + D8 live
    assert all(v == 0.0 for i, v in enumerate(vec) if i != 7 and not 12 <= i < 18)
    assert respark_cond54("seed-a", 3)["receipt_sha256"] == row["receipt_sha256"]
    bank = respark_bank("seed-a", 16)
    assert [r["draw"]["position"] for r in bank] == list(range(16))


def test_counters_increment_from_source():
    counter = ResparkCounter()
    for i in range(8):
        counter.record(respark("seed-a", i, "appetite"))
    snap = counter.snapshot()
    assert snap["resparks_drawn"] == 8 and snap["dropped"] == 0
    assert sum(snap["source_jobs"].values()) == 8
    assert snap["consumers"] == {"appetite": 8} and snap["max_position"] == 7
    with pytest.raises(ValueError):
        counter.record({"label": "RECORDED", "source_job_id": "x",
                        "consumer": "appetite", "position": 0})
    counters = source_counters()
    assert counters["recorded_sources"] == len(RECORDED_SOURCES)
    assert counters["qc67_shots_by_class"]["measured_ibm_hardware"] == 7770112
    assert counters["qc67_shots_by_class"]["legacy_unlabelled_unverified"] == 3584000
    assert QC67_ARCHIVE["dice_table_shots"] == 7770112 + 3584000
    assert counters["live_qpu"] is False


def test_bio12_measured_only_when_fresh_numbers_only():
    fresh = bio12_receipt([0.1] * 12, age_seconds=2.0)
    assert fresh["label"] == "MEASURED" and fresh["raw_retained"] is False
    stale = bio12_receipt([0.1] * 12, age_seconds=60.0)
    assert stale["label"] == "ABSENT" and stale["values"] == [0.0] * 12
    with pytest.raises(ValueError):
        bio12_receipt([0.1] * 11, age_seconds=0.0)
    with pytest.raises(ValueError):
        bio12_receipt([math.nan] * 12, age_seconds=0.0)


def test_folded_waveform_bounded_resident_unbounded_total():
    hashes = [f"chain-{i}" for i in range(500)]
    folded = fold_waveform(hashes, ["seed-a"])
    assert len(folded["vector"]) == 54 and folded["folded_total"] == 501
    assert folded["dropped"] == 0 and folded["bounded_resident_values"] == 54
    again = fold_waveform(hashes, ["seed-a"])
    assert again["recompute_sha256"] == folded["recompute_sha256"]
    assert all(-1.0 <= waveform_sample(folded, k) <= 1.0 for k in range(20))


def test_no_live_link_wording_in_receipts():
    blob = json.dumps([respark("s", i, "world-tick") for i in range(4)]
                      + [source_counters()]).lower()
    for banned in ("live quantum", "live qpu link", "entanglement claim",
                   "bell violation", "new hardware measurement\": true"):
        assert banned not in blob


def test_respark_combo_centered_independent_derivative():
    from beastbox.quantum_feed import (adaptive_alpha, channel_respark,
                                       respark_combo_vector, slow_bias_root)
    chans = [channel_respark("seed-a", 5, i) for i in range(16)]
    assert len({c["hash"] for c in chans}) == 16  # independent per channel
    assert all(c["label"] == RESPARK_LABEL for c in chans)
    assert all(abs(c["centered"] - 2 * (c["bit"] - c["p"])) < 1e-12 for c in chans)
    combo = respark_combo_vector("seed-a", 5, 54)
    assert len(combo["vector"]) == 54
    assert all(-1.0 <= v <= 1.0 for v in combo["vector"])
    assert respark_combo_vector("seed-a", 5, 54)["hash"] == combo["hash"]
    assert respark_combo_vector("seed-a", 6, 54)["hash"] != combo["hash"]
    # Centered feed mean is near zero over time, unlike raw broadcast.
    means = [respark_combo_vector("seed-a", t, 54)["mean_centered"]
             for t in range(60)]
    assert abs(sum(means) / len(means)) < 0.15
    assert isinstance(slow_bias_root("seed-a", 10), float)
    assert 0.03 <= adaptive_alpha([0.0] * 54) <= 0.4
    assert adaptive_alpha([0.99] * 54) == 0.03          # saturation brakes
    assert adaptive_alpha([0.0], scalar=True) <= 0.1     # scalar cap


def test_eternity_psi_recompute_checkpoints_counters():
    from beastbox.quantum_feed import EternityPsi
    psi = EternityPsi(rows=12, cols=9)  # 108 resident, parent test shape
    counters = psi.run(1000)
    assert counters["resident_values"] == 108 and counters["ticks"] == 1000
    assert counters["checkpoints"] == 1 and counters["dropped"] == 0
    assert counters["still_steps"] == 0 and counters["saturation_frac"] == 0.0
    assert counters["diversity"] > 0.05 and abs(counters["mean"]) < 0.2
    assert counters["maxabs"] <= 1.0 and counters["label"] == RESPARK_LABEL
    again = EternityPsi.recompute(psi.seed, 1000, rows=12, cols=9)
    assert again == counters  # recompute identical, chain included
    big = EternityPsi()       # default Psi[12][42]
    assert big.counters()["resident_values"] == 504
    assert big.run(5)["ticks"] == 5


def test_respark_manifest_matches_source_counters():
    manifest = json.loads((ROOT / "evidence/zeref-respark/manifest.json").read_text())
    assert manifest["label"] == RESPARK_LABEL and manifest["live_qpu"] is False
    assert manifest["counters"] == source_counters()
    assert manifest["eternity_12x9_T1000"]["dropped"] == 0
    assert manifest["sample_draws"][0]["source_job_id"] == "dbp2818ou4as73cstj5g"
