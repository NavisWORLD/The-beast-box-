import copy
import json
import subprocess

import pytest

from scripts import zeref_publication_release as R


def fixture():
    payloads = {
        "part00": b"ab",
        "part01": b"cd",
        "tokenizer.json": b"{}",
        "parity-reference.json": json.dumps({
            "schema": "zeref-onnx-parity-reference-v1",
            "checkpoint_sha256": "a" * 64,
            "greedy": [{"onnx_python_ids_equal": True} for _ in range(9)],
        }).encode(),
    }
    manifest = {
        "provenance": {
            "training_steps": 42,
            "checkpoint_sha256": "a" * 64,
            "release_tag": "pin-42",
            "release_asset_sha256": "b" * 64,
        },
        "onnx": {
            "sha256": R.sha(payloads["part00"] + payloads["part01"]),
            "bytes": 4,
            "chunks": [{"file": name, "sha256": R.sha(payloads[name]), "bytes": 2}
                       for name in ("part00", "part01")],
        },
        "tokenizer": {"file": "tokenizer.json", "sha256": R.sha(payloads["tokenizer.json"])},
        "parity": {"onnxruntime_python_vs_torch_greedy": "9/9"},
    }
    payloads["manifest.json"] = json.dumps(manifest).encode()
    release = {"tag_name": "zeref-browser-brain-42", "draft": False, "assets": [
        {"name": name, "size": len(data), "digest": "sha256:" + R.sha(data), "state": "uploaded"}
        for name, data in payloads.items()
    ]}
    pin = {
        "training_steps": 42,
        "checkpoint_sha256": "a" * 64,
        "promotion": {"release_tag": "pin-42", "release_asset_sha256": "b" * 64},
    }
    return pin, manifest, payloads, release


def current(release, payloads):
    return R.release_current("owner/repo", "zeref-browser-brain-42", release,
                             payloads["manifest.json"],
                             lambda *_: payloads["parity-reference.json"])


def test_no_upload_for_exact_release_and_parity():
    pin, manifest, payloads, release = fixture()
    assert R.pin_matches(pin, manifest)
    assert current(release, payloads)
    assert not current(None, payloads)
    retired = copy.deepcopy(release)
    retired["assets"] = retired["assets"][:-1]
    assert not current(retired, payloads)


def test_partial_corrupt_and_bad_parity_dont_pass():
    _, _, payloads, release = fixture()
    wrong = copy.deepcopy(release)
    wrong["assets"][0]["digest"] = "sha256:" + "0" * 64
    assert not current(wrong, payloads)
    wrong = copy.deepcopy(release)
    wrong["assets"][0]["state"] = "new"
    assert not current(wrong, payloads)
    assert not R.release_current("owner/repo", "zeref-browser-brain-42", release,
                                 payloads["manifest.json"], lambda *_: b"bad")
    ref = json.loads(payloads["parity-reference.json"])
    ref["greedy"][0]["onnx_python_ids_equal"] = False
    payloads["parity-reference.json"] = json.dumps(ref).encode()
    for asset in release["assets"]:
        if asset["name"] == "parity-reference.json":
            asset["size"] = len(payloads[asset["name"]])
            asset["digest"] = "sha256:" + R.sha(payloads[asset["name"]])
    assert not current(release, payloads)


def test_graph_identity_allows_reviewed_manifest_ledger_only_change():
    pin, manifest, _, _ = fixture()
    changed = copy.deepcopy(manifest)
    changed["ledger_sha256"] = "new"
    assert R.same_brain(manifest, changed)
    changed["provenance"]["checkpoint_sha256"] = "c" * 64
    assert not R.same_brain(manifest, changed)
    assert not R.pin_matches(pin, changed)
    changed = copy.deepcopy(manifest)
    changed["onnx"]["sha256"] = "c" * 64
    assert not R.same_brain(manifest, changed)


def test_only_changed_assets_upload(tmp_path):
    _, manifest, payloads, release = fixture()
    for name, data in payloads.items():
        (tmp_path / name).write_bytes(data)
    assert R.changed_asset_names(tmp_path, release, manifest) == []
    (tmp_path / "manifest.json").write_bytes(b"new metadata")
    changed = R.changed_asset_names(tmp_path, release, manifest)
    assert changed == [str(tmp_path / "manifest.json")]
    assert len(R.changed_asset_names(tmp_path, None, manifest)) == len(payloads)


def test_missing_release_only_404_recovers_other_errors_fail_closed():
    def missing(*_):
        raise subprocess.CalledProcessError(1, "gh", stderr="gh: not found (HTTP 404)")
    assert R.release_info("owner/repo", "tag", missing) is None

    def service_fail(*_):
        raise subprocess.CalledProcessError(1, "gh", stderr="HTTP 503")
    with pytest.raises(subprocess.CalledProcessError):
        R.release_info("owner/repo", "tag", service_fail)


def test_select_exact_graph_not_latest_different_brain(monkeypatch):
    _, manifest, _, _ = fixture()
    newer = "1" * 40
    older = "2" * 40
    parent = "3" * 40
    wrong = copy.deepcopy(manifest)
    wrong["onnx"]["sha256"] = "9" * 64
    monkeypatch.setattr(R, "candidates", lambda *_: [
        (200, 1, newer, newer), (123, 2, older, older)])
    fetched = []
    def call(*args):
        if args[:2] == ("git", "fetch"):
            fetched.append(args[-1])
            return ""
        if args[:2] == ("git", "rev-parse"):
            return (fetched[-1] if args[-1] == "FETCH_HEAD" else parent) + "\n"
        if args[:2] == ("git", "show"):
            return json.dumps(wrong if args[-1].startswith(newer) else manifest)
        if args[:2] == ("git", "diff-tree"):
            return R.MANIFEST + "\n"
        if args[:2] == ("gh", "api") and args[-1].endswith("/attempts/2"):
            return json.dumps({"path": R.EXPORT_WORKFLOW, "head_branch": "main",
                               "head_sha": parent, "status": "completed", "conclusion": "success"})
        if args[:2] == ("gh", "api"):
            return json.dumps({"artifacts": [{"name": "zeref-browser-brain-export-123-2",
                                             "expired": False, "size_in_bytes": 1_000_001}]})
        raise AssertionError(args)
    result = R.select_export("owner/repo", manifest, call)
    assert result["run_id"] == 123 and result["head"] == older
    assert fetched == [newer, older]


def _select_call(manifest, parents, changes, source_parent, fetched=None):
    def call(*args):
        if args[:2] == ("git", "fetch"):
            if fetched is not None:
                fetched.append(args)
            return ""
        if args[:2] == ("git", "rev-parse"):
            if args[-1] == "FETCH_HEAD":
                return next(iter(parents)) + "\n"
            return "\n".join(parents[args[-1].removesuffix("^@")]) + "\n"
        if args[:2] == ("git", "show"):
            return json.dumps(manifest)
        if args[:2] == ("git", "diff-tree"):
            return changes[args[-1]]
        if args[:2] == ("gh", "api") and "/attempts/" in args[-1]:
            return json.dumps({"path": R.EXPORT_WORKFLOW, "head_branch": "main",
                               "head_sha": source_parent, "status": "completed",
                               "conclusion": "success"})
        if args[:2] == ("gh", "api"):
            return json.dumps({"artifacts": [{"name": "zeref-browser-brain-export-123-2",
                                             "expired": False, "size_in_bytes": 1_000_001}]})
        raise AssertionError(args)
    return call


def test_select_export_walks_through_merge_commit_on_top(monkeypatch):
    # Cycle 127 shape: merge-main-into-branch head on top of the true export
    # commit, whose parent is the export run's head.
    _, manifest, _, _ = fixture()
    merge_head, export, main_side, source_parent = "a" * 40, "b" * 40, "c" * 40, "d" * 40
    monkeypatch.setattr(R, "candidates", lambda *_: [(123, 2, merge_head, merge_head)])
    fetched = []
    call = _select_call(
        manifest,
        {merge_head: [export, main_side], export: [source_parent]},
        {merge_head: "", export: R.MANIFEST + "\n"},
        source_parent, fetched)
    result = R.select_export("owner/repo", manifest, call)
    assert result == {"run_id": 123,
                      "artifact_name": "zeref-browser-brain-export-123-2",
                      "head": export}
    assert f"--depth={R.MAX_MERGE_WALK + 4}" in fetched[0]


def test_select_export_refuses_to_walk_past_regular_commit(monkeypatch):
    # A non-merge commit on top of a qualifying export commit is not a
    # fresh-check refresh; fail closed instead of selecting the ancestor.
    _, manifest, _, _ = fixture()
    head, export, source_parent = "a" * 40, "b" * 40, "d" * 40
    monkeypatch.setattr(R, "candidates", lambda *_: [(123, 2, head, head)])
    call = _select_call(
        manifest,
        {head: [export], export: [source_parent]},
        {head: "scripts/evil.py\n", export: R.MANIFEST + "\n"},
        source_parent)
    with pytest.raises(RuntimeError, match="no nonexpired"):
        R.select_export("owner/repo", manifest, call)


def test_deleted_export_branch_recovered_from_exact_manifest_pr():
    head = "4" * 40
    branch = "zeref/browser-brain-export-42-123-2"
    def call(*args):
        if args[:2] == ("git", "ls-remote"):
            return ""
        if "commits?" in args[-1]:
            return json.dumps([{"sha": "5" * 40}])
        return json.dumps([{"merged_at": "2026-12-28T00:00:00Z", "head": {
            "ref": branch, "sha": head, "repo": {"full_name": "owner/repo"},
        }}])
    assert list(R.candidates("owner/repo", 42, call)) == [(123, 2, head, head)]


def test_corrupt_but_self_consistent_parity_receipt_requires_repair():
    _, _, payloads, release = fixture()
    payloads["parity-reference.json"] = b"not json"
    for asset in release["assets"]:
        if asset["name"] == "parity-reference.json":
            asset["size"] = len(payloads[asset["name"]])
            asset["digest"] = "sha256:" + R.sha(payloads[asset["name"]])
    assert not current(release, payloads)
