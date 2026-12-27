"""Proposed tests for cond cluster/recorded pairing (patch proposal).

Place at tests/test_cond_cluster_pairing.py. Measurement is report-only:
nothing here may become a gate, selection, or promotion input.
"""
import os
import sys

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("safetensors")
sys.path[:0] = ["models", "scripts", "."]


def _trainer(monkeypatch, pair="cluster"):
    monkeypatch.setenv("ZEREF_COND54", "1")
    monkeypatch.setenv("ZEREF_COND54_PAIR", pair)
    sys.modules.pop("zeref_continuation_006", None)
    import zeref_continuation_006 as Z
    return Z


def test_cluster_pick_is_position_independent_and_shared(monkeypatch):
    Z = _trainer(monkeypatch)
    bank = [[float(i)] * 54 for i in range(64)]
    a = {"input": [1, 2], "cond_cluster": "subject:math"}
    b = {"input": [9, 9, 9], "cond_cluster": "subject:math"}
    assert Z.cond54_pick(bank, a, 0) == Z.cond54_pick(bank, b, 37)
    assert Z.COND54_PAIR == "cluster"


def test_recorded_cond_wins_and_unlabelled_is_absent(monkeypatch):
    Z = _trainer(monkeypatch)
    bank = [[float(i)] * 54 for i in range(64)]
    rec = {"cond_cluster": "subject:math",
           "recorded_cond62": [0.5] * 62,
           "recorded_cond62_mask": [True] * 62,
           "recorded_cond_source": "RECORDED talk cond62 receipt"}
    assert Z.cond54_pick(bank, rec, 3) == [0.5] * 54
    unlabelled = {"recorded_cond62": [0.5] * 62}
    assert Z.cond54_recorded(unlabelled) is None


def test_cluster_ab_is_measurement_not_blocker(monkeypatch, tmp_path):
    Z = _trainer(monkeypatch)
    # Seed a tiny bank directly; no tick file needed for the A/B shape.
    Z._COND_BANK[:] = [[0.01 * i] * 54 for i in range(16)]
    from rawrphos.architecture.model import (
        RawrphosConfig, RawrphosLM, upgrade_to_cond54,
        upgrade_to_hebbian, upgrade_to_trinity)
    torch.manual_seed(0)
    m = upgrade_to_cond54(upgrade_to_hebbian(upgrade_to_trinity(
        RawrphosLM(RawrphosConfig(vocab_size=64, d_model=32, n_layers=2,
                                  n_heads=2, max_seq_len=16)))))
    rows = [
        {"input": [1, 2, 3], "target": [-100, 4, 5],
         "cond_cluster": "subject:math"},
        {"input": [2, 3, 4], "target": [-100, 5, 6],
         "cond_cluster": "subject:science"},
    ]
    ab = Z.cond_cluster_ab(m, rows)
    for k in ("unconditioned", "zeros", "real", "shuffled",
              "real_minus_shuffled_nats", "corrective_action"):
        assert k in ab
    assert ab["report_only"] is True
    assert ab["gate_input"] is False and ab["blocker"] is False
    assert ab["promotion_input"] is False


def test_pool_entry_preserves_cond_fields():
    sys.path[:0] = ["scripts"]
    from zeref_mouth12_train import pool_entry
    e = pool_entry({"input": [1], "target": [2], "source": "x",
                    "cond_cluster": "dict-pos:noun",
                    "recorded_cond62": [0.0] * 62,
                    "recorded_cond_source": "RECORDED"})
    assert e["cond_cluster"] == "dict-pos:noun"
    assert e["recorded_cond_source"] == "RECORDED"
