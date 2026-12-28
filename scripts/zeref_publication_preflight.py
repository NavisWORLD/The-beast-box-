"""Decide whether the browser export is new or a verified pending owner PR.

The scheduled export is a single writer. A preserved export branch is not live
and is not merged by this module. Reuse its audited run rather than consuming
another runner for the same pinned bytes after Actions PR creation is denied.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Callable

PIN = "apps/beastbox-cloud/lib/rawrphos-public-pin.json"
MANIFEST = "evidence/zeref-browser-brain-001/manifest.json"
EXPORT_FILES = {
    MANIFEST,
    "tests/test_zeref_onnx_export_contract.py",
    "evidence/zeref-browser-brain-001/README.md",
}
PREFIX = "zeref/browser-brain-export-"
WORKFLOW = ".github/workflows/zeref-browser-brain-export.yml"
SHA = re.compile(r"[0-9a-f]{64}")


def matches_pin(pin: dict, manifest: dict) -> bool:
    """Exact provenance plus the pinned conditioning and parity contract."""
    p = manifest.get("provenance") or {}
    c = manifest.get("conditioning") or {}
    promotion = pin["promotion"]
    trained_step = (promotion.get("step_signal") or {}).get("trained") is True
    width = c.get("dimensions")
    conditioning_ok = (
        type(width) is int
        and width in (54, 62)
        and (not trained_step or width == 62)
        and c.get("input") == f"condition{width}"
        and c.get("path") == f"cond{width}_direct"
        and (width == 54 or (
            c.get("cond_width") == 62
            and c.get("cond_extra_dim") == 8
            and c.get("step_slots_54_61_live") is True
            and (not trained_step or c.get("step_signal_trained") is True)
        ))
    )
    return (
        p.get("training_steps") == pin["training_steps"]
        and p.get("checkpoint_sha256") == pin["checkpoint_sha256"]
        and p.get("release_tag") == promotion["release_tag"]
        and p.get("release_asset_sha256") == promotion["release_asset_sha256"]
        and conditioning_ok
        and (manifest.get("parity") or {}).get(
            "onnxruntime_python_vs_torch_greedy") == "9/9"
        and isinstance((manifest.get("onnx") or {}).get("sha256"), str)
        and SHA.fullmatch(manifest["onnx"]["sha256"]) is not None
    )


def command(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def plan(pin: dict, manifest: dict, repo: str, call: Callable = command) -> dict:
    if matches_pin(pin, manifest):
        return {"mode": "current", "reason": "exact pin, conditioning and parity already landed"}

    prs = json.loads(call("gh", "pr", "list", "--repo", repo, "--state", "open",
                          "--limit", "100", "--json", "headRefName"))
    if any(p["headRefName"].startswith(PREFIX) for p in prs):
        return {"mode": "wait", "reason": "an export PR is already open"}

    # Search only the exact pin's run-scoped namespace. A similar step is
    # insufficient: every reused branch must match the full checkpoint and
    # release identity, the original workflow run parent, and its artifact.
    prefix = f"{PREFIX}{pin['training_steps']}-"
    rows = call("git", "ls-remote", "--heads", "origin", f"refs/heads/{prefix}*")
    candidates = []
    for row in rows.splitlines():
        head, ref = row.split("\t", 1)
        if not ref.startswith("refs/heads/"):
            continue
        branch = ref.removeprefix("refs/heads/")
        match = re.fullmatch(re.escape(prefix) + r"(\d+)-(\d+)", branch)
        if match and re.fullmatch(r"[0-9a-f]{40}", head):
            candidates.append((int(match[1]), int(match[2]), head, branch))
    recoverable = []
    for run_id, attempt, head, branch in sorted(candidates, reverse=True):
        call("git", "fetch", "--depth=2", "--no-tags", "origin", f"refs/heads/{branch}")
        if call("git", "rev-parse", "FETCH_HEAD").strip() != head:
            raise RuntimeError("candidate branch moved during verification")
        candidate = json.loads(call("git", "show", f"{head}:{MANIFEST}"))
        if not matches_pin(pin, candidate):
            continue

        history = json.loads(call("gh", "pr", "list", "--repo", repo, "--head", branch,
                                  "--state", "all", "--limit", "100", "--json", "state"))
        if any(p["state"] == "CLOSED" for p in history):
            # Closing a promotion/export PR is the owner's veto. Do not
            # re-open it or bypass it with another same-pin export.
            return {"mode": "wait", "reason": "same-pin export PR was closed by owner"}
        if history:
            continue

        changes = set(call("git", "diff-tree", "--no-commit-id", "--name-only",
                           "-r", head).splitlines())
        if MANIFEST not in changes or not changes <= EXPORT_FILES:
            continue
        parent = call("git", "rev-parse", f"{head}^").strip()
        run = json.loads(call("gh", "api", f"repos/{repo}/actions/runs/{run_id}/attempts/{attempt}"))
        if (
            run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or run.get("path") != WORKFLOW
            or run.get("head_sha") != parent
            or run.get("head_branch") != "main"
        ):
            continue
        artifacts = json.loads(call("gh", "api", f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100"))
        name = f"zeref-browser-brain-export-{run_id}-{attempt}"
        if not any(a.get("name") == name and a.get("expired") is False
                   and a.get("size_in_bytes", 0) > 0 for a in artifacts["artifacts"]):
            continue
        recoverable.append((branch, head, run_id, attempt))

    if recoverable:
        branch, head, run_id, attempt = recoverable[0]
        return {"mode": "recover", "reason": "verified preserved export run awaits owner PR",
                "branch": branch, "head": head, "run_id": run_id, "attempt": attempt}
    return {"mode": "export", "reason": "pin or export contract differs, no recoverable candidate"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pin = json.loads(Path(PIN).read_text())
    manifest = json.loads(Path(MANIFEST).read_text())
    result = plan(pin, manifest, args.repo)
    print(json.dumps(result, sort_keys=True))
    with args.output.open("a") as out:
        out.write(f"export_needed={'true' if result['mode'] == 'export' else 'false'}\n")
        out.write(f"pin_step={pin['training_steps']}\n")
        out.write(f"recovery_branch={result.get('branch', '')}\n")
        out.write(f"recovery_head={result.get('head', '')}\n")


if __name__ == "__main__":
    main()
