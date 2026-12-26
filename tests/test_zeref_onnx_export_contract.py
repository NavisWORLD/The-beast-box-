"""Contract for the in-browser brain exporter (Cory, 2026-11-20: Zeref talks on GitHub Pages).

Static checks only (CI has no onnx/onnxruntime): the exporter reads the public pin, verifies the
checkpoint sha through the Engine, re-proves greedy parity, ships chunks under 50 MB, records
provenance, and never writes the pin, gates, senses or private state.
"""
import json
from pathlib import Path

SRC = Path("scripts/zeref_onnx_export.py").read_text(encoding="utf-8")
MANIFEST = json.loads(Path("evidence/zeref-browser-brain-001/manifest.json").read_text(encoding="utf-8"))


def test_exporter_reads_pin_and_verifies_checkpoint():
    assert "apps/beastbox-cloud/lib/rawrphos-public-pin.json" in SRC
    assert 'expected_sha256=pin["checkpoint_sha256"]' in SRC
    assert ".write_text" not in SRC.split("rawrphos-public-pin.json")[0][-200:]
    for banned in ("zeref_promote_pin", "state12", "identity.json", "BEASTBOX_GITHUB_DISPATCH_TOKEN"):
        assert banned not in SRC


def test_exporter_proves_parity_and_chunks_under_github_limits():
    assert "CHUNK = 45 * 1024 * 1024" in SRC
    assert "return 0 if ok == len(GREEDY_CASES) else 1" in SRC
    assert "REPETITION_PENALTY" in SRC and "NO_REPEAT_NGRAM" in SRC
    assert 'input_names = ["ids", "pk", "pv", "ps", "fast", cond_input_name]' in SRC
    assert '"condition62" if cfg.cond_extra_dim else "condition54"' in SRC
    assert 'kwargs["condition54"] = condition' in SRC
    assert "conditioned_logit_delta <= 0" in SRC
    assert "onnx_probe = sess.run(None, onnx_probe_inputs)[0]" in SRC
    assert "onnx_probe.shape != torch_probe.shape" in SRC
    assert "logits.ndim != 2" in SRC
    assert "return logits.astype(np.float32)" in SRC
    assert '"cond62_direct" if cfg.cond_extra_dim else "cond54_direct"' in SRC
    assert '"slots_54_61"' in SRC and '"step_slots_54_61_live"' in SRC
    assert '"step_slot_map"' in SRC
    assert "condition54_weight_receipt" in SRC
    assert "direct_weight_std" in SRC
    assert "direct_weight_spectral_norm" in SRC
    assert "trained_steps" in SRC
    assert '"cond_in.weight" in group' in SRC
    assert '"optimizer_group_param_names"' in SRC
    assert '"cycle_optimizer_updates"' in SRC
    assert '"kept_training_steps_total"' in SRC
    assert '"direct_optimizer_provenance": "passed"' in SRC
    assert "1e-4 <= dispersion <= 2.0" in SRC
    assert "condition54_step_receipts" in SRC
    assert '"prefill_seq_gt_1"' in SRC
    assert 'f"decode_step_{step}"' in SRC
    assert '"c54_hash"' in SRC and '"max_logit_shift"' in SRC
    assert '"per_token_dynamic": True' in SRC
    assert "state_update_contract" in SRC


def test_recorded_manifest_provenance():
    p = MANIFEST["provenance"]
    assert p["training_steps"] == 55344
    assert p["checkpoint_sha256"].startswith("f2b7286a5c85")
    assert p["release_tag"] == "zeref-006-cycle-116-f2b7286a5c85"
    assert MANIFEST["parity"]["onnxruntime_python_vs_torch_greedy"] == "9/9"
    assert all(c["bytes"] < 50_000_000 for c in MANIFEST["onnx"]["chunks"])
    assert sum(c["bytes"] for c in MANIFEST["onnx"]["chunks"]) == MANIFEST["onnx"]["bytes"]
    assert MANIFEST["decoding"]["repetition_penalty"] == 1.15 and MANIFEST["decoding"]["no_repeat_ngram"] == 3
    assert MANIFEST["senses"].startswith("none")
