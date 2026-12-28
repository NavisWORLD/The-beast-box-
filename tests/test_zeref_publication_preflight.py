import copy
import json

from scripts.zeref_publication_preflight import MANIFEST, matches_pin, plan


PIN = {
    "training_steps": 42,
    "checkpoint_sha256": "1" * 64,
    "promotion": {
        "release_tag": "pin-42",
        "release_asset_sha256": "2" * 64,
        "step_signal": {"trained": True},
    },
}
CURRENT = {
    "provenance": {
        "training_steps": 42,
        "checkpoint_sha256": "1" * 64,
        "release_tag": "pin-42",
        "release_asset_sha256": "2" * 64,
    },
    "conditioning": {
        "input": "condition62",
        "path": "cond62_direct",
        "dimensions": 62,
        "cond_extra_dim": 8,
        "cond_width": 62,
        "step_slots_54_61_live": True,
        "step_signal_trained": True,
    },
    "parity": {"onnxruntime_python_vs_torch_greedy": "9/9"},
    "onnx": {"sha256": "3" * 64},
}
BRANCH = "zeref/browser-brain-export-42-123-1"
HEAD = "a" * 40
PARENT = "b" * 40
REPO = "owner/repo"


def test_exact_cond62_does_not_reexport_or_query_network():
    def never(*args):
        raise AssertionError(args)

    assert plan(PIN, CURRENT, REPO, never)["mode"] == "current"


def test_legacy_cond54_only_when_pin_does_not_require_trained_step():
    legacy = copy.deepcopy(CURRENT)
    legacy["conditioning"] = {
        "input": "condition54", "path": "cond54_direct", "dimensions": 54,
    }
    assert not matches_pin(PIN, legacy)
    pin = copy.deepcopy(PIN)
    pin["promotion"]["step_signal"]["trained"] = False
    assert matches_pin(pin, legacy)


def test_exact_checkpoint_contract_handles_rollback_same_step_and_bad_parity():
    for field in ("training_steps", "checkpoint_sha256", "release_tag",
                  "release_asset_sha256"):
        changed = copy.deepcopy(CURRENT)
        changed["provenance"][field] = None
        assert not matches_pin(PIN, changed)
    advanced_manifest = copy.deepcopy(CURRENT)
    advanced_manifest["provenance"]["training_steps"] += 1
    assert not matches_pin(PIN, advanced_manifest)
    corrupted = copy.deepcopy(CURRENT)
    corrupted["parity"]["onnxruntime_python_vs_torch_greedy"] = "8/9"
    assert not matches_pin(PIN, corrupted)
    corrupted = copy.deepcopy(CURRENT)
    corrupted["conditioning"]["cond_width"] = 54
    assert not matches_pin(PIN, corrupted)


def fake_call(*, open_pr=False, closed=False, parent=PARENT, artifact=True,
              candidate=None, additional_change=False, wrong_head=False):
    candidate = CURRENT if candidate is None else candidate
    def call(*args):
        if args[:3] == ("gh", "pr", "list"):
            if "--head" not in args:
                return json.dumps([{"headRefName": BRANCH}] if open_pr else [])
            return json.dumps([{"state": "CLOSED"}] if closed else [])
        if args[:2] == ("git", "ls-remote"):
            return HEAD + "\trefs/heads/" + BRANCH + "\n"
        if args[:2] == ("git", "fetch"):
            return ""
        if args[:2] == ("git", "rev-parse"):
            if args[-1] == "FETCH_HEAD":
                return ("c" * 40 if wrong_head else HEAD) + "\n"
            return PARENT + "\n"
        if args[:2] == ("git", "show"):
            return json.dumps(candidate)
        if args[:2] == ("git", "diff-tree"):
            return MANIFEST + "\n" + ("unrelated.py\n" if additional_change else "")
        if args[:2] == ("gh", "api"):
            if args[-1].endswith("/attempts/1"):
                return json.dumps({
                    "status": "completed", "conclusion": "success",
                    "path": ".github/workflows/zeref-browser-brain-export.yml",
                    "head_sha": parent, "head_branch": "main",
                })
            return json.dumps({"artifacts": [{
                "name": "zeref-browser-brain-export-123-1",
                "expired": not artifact, "size_in_bytes": 12345,
            }]})
        raise AssertionError(args)
    return call


def test_existing_pr_and_owner_veto_wait():
    assert plan(PIN, {}, REPO, fake_call(open_pr=True))["mode"] == "wait"
    assert plan(PIN, {}, REPO, fake_call(closed=True))["mode"] == "wait"


def test_verified_preserved_run_reuses_branch_instead_of_rebuilding():
    result = plan(PIN, {}, REPO, fake_call())
    assert result["mode"] == "recover"
    assert (result["branch"], result["head"], result["run_id"], result["attempt"]) == (
        BRANCH, HEAD, 123, 1,
    )


def test_reject_wrong_parent_expired_artifact_unrelated_diff_wrong_pin():
    for call in (
        fake_call(parent="c" * 40),
        fake_call(artifact=False),
        fake_call(additional_change=True),
        fake_call(candidate={}),
    ):
        assert plan(PIN, {}, REPO, call)["mode"] == "export"


def test_branch_moving_fails_closed():
    try:
        plan(PIN, {}, REPO, fake_call(wrong_head=True))
    except RuntimeError as exc:
        assert "moved" in str(exc)
    else:
        raise AssertionError("moving candidate was accepted")
