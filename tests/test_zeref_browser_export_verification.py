import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_zeref_browser_export as verify  # noqa: E402


def _write_export(root: Path) -> None:
    checkpoint_sha = "a" * 64
    onnx = b"verified onnx bytes"
    chunk = root / "zeref-step.onnx.part00"
    chunk.write_bytes(onnx)
    tokenizer = root / "tokenizer.json"
    tokenizer.write_text('{"vocab":{}}', encoding="utf-8")
    manifest = {
            "provenance": {"checkpoint_sha256": checkpoint_sha},
            "onnx": {
                "bytes": len(onnx),
                "sha256": hashlib.sha256(onnx).hexdigest(),
                "chunks": [
                    {
                        "file": chunk.name,
                        "bytes": len(onnx),
                        "sha256": hashlib.sha256(onnx).hexdigest(),
                    }
                ],
            },
            "tokenizer": {
                "file": tokenizer.name,
                "sha256": hashlib.sha256(tokenizer.read_bytes()).hexdigest(),
            },
            "parity": {"onnxruntime_python_vs_torch_greedy": "9/9"},
        }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "parity-reference.json").write_text(
        json.dumps(
            {
                "checkpoint_sha256": checkpoint_sha,
                "greedy": [{"onnx_python_ids_equal": True} for _ in range(9)],
            }
        ),
        encoding="utf-8",
    )


def test_export_verifier_accepts_consistent_chunks_and_parity(tmp_path):
    _write_export(tmp_path)
    result = verify.verify_export(tmp_path)
    assert result["parity"] == "9/9"
    assert result["bytes"] == len(b"verified onnx bytes")


def test_export_verifier_rejects_chunk_mismatch(tmp_path):
    _write_export(tmp_path)
    (tmp_path / "zeref-step.onnx.part00").write_bytes(b"stale graph")
    with pytest.raises(ValueError, match="chunk hash or size mismatch"):
        verify.verify_export(tmp_path)


def test_export_verifier_rejects_checkpoint_mismatch_in_parity_reference(tmp_path):
    _write_export(tmp_path)
    reference = json.loads((tmp_path / "parity-reference.json").read_text())
    reference["checkpoint_sha256"] = "b" * 64
    (tmp_path / "parity-reference.json").write_text(json.dumps(reference))
    with pytest.raises(ValueError, match="parity evidence"):
        verify.verify_export(tmp_path)


def test_export_verifier_rejects_aggregate_mismatch(tmp_path):
    _write_export(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["onnx"]["sha256"] = "b" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="aggregate hash or size mismatch"):
        verify.verify_export(tmp_path)
