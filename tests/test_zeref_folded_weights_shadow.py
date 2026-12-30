"""Exact storage adapter regressions; no production routing."""
from pathlib import Path
import hashlib
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_folded_weights_shadow import PAGE, build, restore, run


def test_fold_exact_and_corruption(tmp_path):
    graph = tmp_path / "graph.onnx"
    block = bytes(range(256)) * (PAGE // 256)
    source = block + block + b"tail"
    graph.write_bytes(source)
    expected = hashlib.sha256(source).hexdigest()
    rows = run(graph, expected, tmp_path / "exports")
    assert len(rows) == 2
    for row in rows:
        assert row["duplicate_payload_bytes"] == PAGE
        assert row["reconstructed_sha256"] == expected
        assert row["exact_ranges"] == 32
        assert row["archive_bytes"] < len(source)
    good = tmp_path / "exports" / "raw.cstfold"
    store, root, total = restore(good)
    assert total == len(source)
    assert store.read_range(root, PAGE-8, PAGE+8, max_output_bytes=16) == source[PAGE-8:PAGE+8]
    with pytest.raises(ValueError):
        store.read_range(root, 0, 17, max_output_bytes=16)
    bad = tmp_path / "bad.cstfold"
    for data in (good.read_bytes()[:-1], good.read_bytes()+b"x"):
        bad.write_bytes(data)
        with pytest.raises(ValueError):
            restore(bad)
    changed = bytearray(good.read_bytes())
    changed[150] ^= 1
    bad.write_bytes(changed)
    with pytest.raises(ValueError):
        restore(bad)
    with pytest.raises(ValueError):
        run(graph, "0"*64, tmp_path / "incorrect")


def test_empty_rejected(tmp_path):
    graph = tmp_path / "empty"
    graph.write_bytes(b"")
    with pytest.raises(ValueError):
        run(graph, hashlib.sha256(b"").hexdigest(), tmp_path)


def test_compressed_payload_tamper(tmp_path):
    graph = tmp_path / "graph"
    graph.write_bytes(b"Z" * PAGE)
    archive = tmp_path / "archive"
    build(graph, archive, True)
    corrupt = bytearray(archive.read_bytes())
    corrupt[-1] ^= 1
    archive.write_bytes(corrupt)
    # A malformed DEFLATE stream must not return apparently valid bytes.
    with pytest.raises((ValueError, __import__("zlib").error)):
        restore(archive)
