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
        if args[:2] == ("git", "rev-list"):
            return args[-1] + "\n"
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


def test_select_walks_past_merge_main_head_to_export_commit(monkeypatch):
    # Pin 58864 regression: the export branch head was a merge-main commit
    # on top of the true export commit, so head-only diff/parent checks
    # rejected the valid artifact and the release never published.
    _, manifest, _, _ = fixture()
    merge_head = "6" * 40
    export_commit = "7" * 40
    parent = "8" * 40
    monkeypatch.setattr(R, "candidates", lambda *_: [(123, 1, merge_head, merge_head)])
    def call(*args):
        if args[:2] == ("git", "fetch"):
            return ""
        if args[:2] == ("git", "rev-parse"):
            if args[-1] == "FETCH_HEAD":
                return merge_head + "\n"
            return (export_commit if args[-1].startswith(merge_head) else parent) + "\n"
        if args[:2] == ("git", "rev-list"):
            return merge_head + "\n" + export_commit + "\n" + parent + "\n"
        if args[:2] == ("git", "show"):
            if args[-1].startswith(parent):
                raise subprocess.CalledProcessError(1, "git")
            return json.dumps(manifest)
        if args[:2] == ("git", "diff-tree"):
            # Merge commits produce no diff-tree file list; only the export
            # commit itself carries the allowed manifest change.
            return "" if args[-1] == merge_head else R.MANIFEST + "\n"
        if args[:2] == ("gh", "api") and args[-1].endswith("/attempts/1"):
            return json.dumps({"path": R.EXPORT_WORKFLOW, "head_branch": "main",
                               "head_sha": parent, "status": "completed",
                               "conclusion": "success"})
        if args[:2] == ("gh", "api"):
            return json.dumps({"artifacts": [{"name": "zeref-browser-brain-export-123-1",
                                             "expired": False, "size_in_bytes": 1_000_001}]})
        raise AssertionError(args)
    result = R.select_export("owner/repo", manifest, call)
    assert result["run_id"] == 123
    assert result["head"] == merge_head
    assert result["export_commit"] == export_commit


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
