"""Exercise the real export receipt stamp against both known README formats."""
import json
from pathlib import Path

import pytest

from scripts.zeref_browser_export_stamp import stamp

OLD = "a" * 64
NEW = "b" * 64
GRAPH = "c" * 64
OLD_TAG = "zeref-006-cycle-131-" + OLD[:12]
NEW_TAG = "zeref-006-cycle-132-" + NEW[:12]


def fixture(root, legacy=False):
    e = root / "evidence/zeref-browser-brain-001"
    e.mkdir(parents=True)
    (root / "tests").mkdir()
    (e / "manifest.json").write_text(json.dumps({
        "provenance": {"training_steps": 60464, "checkpoint_sha256": NEW, "release_tag": NEW_TAG},
        "onnx": {"sha256": GRAPH, "bytes": 100, "chunks": [{"bytes": 40, "sha256": "d"*64}, {"bytes": 60, "sha256": "e"*64}]},
        "parity": {"onnxruntime_python_vs_torch_greedy": "9/9"},
    }))
    source = f"step 60144, sha256 {OLD[:12]}…, release {OLD_TAG}" if legacy else f"step 60144, SHA-256 `{OLD}`, release `{OLD_TAG}`"
    readme = e / "README.md"
    readme.write_text(f"# export record (2026-12-30)\n\n- Source: pinned checkpoint {source}.\n- Exporter: stale old graph `{OLD}`\n- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9. Verified on runner [123](https://github.com/NavisWORLD/The-beast-box-/actions/runs/123).\n- JS/WASM pending.\n")
    test = root / "tests/test_zeref_onnx_export_contract.py"
    test.write_text(f'assert p["training_steps"] == 60144\nassert p["checkpoint_sha256"].startswith("{OLD[:12]}")\nassert p["release_tag"] == "{OLD_TAG}"\n')
    return readme, test


@pytest.mark.parametrize("legacy", [False, True])
def test_manifest_and_run_replace_every_stale_fact(tmp_path, legacy):
    readme, test = fixture(tmp_path, legacy)
    stamp(tmp_path, "456", "2")
    text = readme.read_text()
    assert NEW in text and GRAPH in text and NEW_TAG in text
    assert "2 chunks" in text and "100 bytes" in text
    assert "/actions/runs/456/attempts/2" in text and "after this stamp" in text
    assert OLD not in text and "/runs/123" not in text and OLD_TAG not in text
    assert "JS/WASM pending." in text
    assert NEW_TAG in test.read_text() and "60464" in test.read_text()


@pytest.mark.parametrize("failure", ["missing", "duplicate", "parity", "run"])
def test_bad_stamp_does_not_touch_either_file(tmp_path, failure):
    readme, test = fixture(tmp_path)
    run = "456"
    if failure == "missing":
        readme.write_text(readme.read_text().replace("- Python parity", "- Old parity"))
    elif failure == "duplicate":
        readme.write_text(readme.read_text() + "- Exporter: duplicate\n")
    elif failure == "parity":
        p = readme.parent / "manifest.json"
        m = json.loads(p.read_text())
        m["parity"]["onnxruntime_python_vs_torch_greedy"] = "8/9"
        p.write_text(json.dumps(m))
    else:
        run = "invalid"
    before = readme.read_bytes(), test.read_bytes()
    with pytest.raises(ValueError):
        stamp(tmp_path, run, "1")
    assert before == (readme.read_bytes(), test.read_bytes())
