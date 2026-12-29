"""Retry the browser release by exact pinned graph provenance, never by newest run.

A current release is a verified no-op. The release's metadata digests are
checked before downloading anything; only its small parity receipt is read.
A pending release may recover the original export artifact, including a
merged export PR whose branch has since been deleted. No PR or pin writes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from scripts.verify_zeref_browser_export import verify_export

PIN = "apps/beastbox-cloud/lib/rawrphos-public-pin.json"
MANIFEST = "evidence/zeref-browser-brain-001/manifest.json"
PREFIX = "zeref/browser-brain-export-"
EXPORT_WORKFLOW = ".github/workflows/zeref-browser-brain-export.yml"
ALLOWED_FILES = {
    MANIFEST,
    "tests/test_zeref_onnx_export_contract.py",
    "evidence/zeref-browser-brain-001/README.md",
}


def command(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin_matches(pin: dict, manifest: dict) -> bool:
    p = manifest["provenance"]
    promotion = pin["promotion"]
    return (
        p["training_steps"] == pin["training_steps"]
        and p["checkpoint_sha256"] == pin["checkpoint_sha256"]
        and p["release_tag"] == promotion["release_tag"]
        and p["release_asset_sha256"] == promotion["release_asset_sha256"]
        and manifest["parity"]["onnxruntime_python_vs_torch_greedy"] == "9/9"
    )


def same_brain(a: dict, b: dict) -> bool:
    keys = ("training_steps", "checkpoint_sha256", "release_tag", "release_asset_sha256")
    return (
        all(a["provenance"][k] == b["provenance"][k] for k in keys)
        and a["onnx"] == b["onnx"]
        and a["tokenizer"] == b["tokenizer"]
        and a["parity"]["onnxruntime_python_vs_torch_greedy"] == "9/9"
        and b["parity"]["onnxruntime_python_vs_torch_greedy"] == "9/9"
    )


def release_info(repo: str, tag: str, call=command) -> dict | None:
    try:
        result = json.loads(call("gh", "api", f"repos/{repo}/releases/tags/{tag}"))
    except subprocess.CalledProcessError as exc:
        if "HTTP 404" in (exc.stderr or ""):
            return None  # Missing release is recoverable; auth/transport failures are not.
        raise
    if result.get("tag_name") != tag or result.get("draft") is not False:
        raise ValueError("release identity is wrong or release is not public")
    return result


def metadata_matches(asset: dict, digest: str, size: int | None = None) -> bool:
    return (
        asset.get("digest") == "sha256:" + digest
        and isinstance(asset.get("size"), int)
        and asset["size"] > 0
        and (size is None or asset["size"] == size)
        and asset.get("state") == "uploaded"
    )


def read_public_parity(repo: str, tag: str) -> bytes:
    url = f"https://github.com/{repo}/releases/download/{tag}/parity-reference.json"
    with urllib.request.urlopen(url, timeout=45) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("parity reference exceeds byte cap")
    return raw


def release_current(repo: str, tag: str, release: dict | None,
                    manifest_bytes: bytes, read_parity=read_public_parity) -> bool:
    if release is None:
        return False
    manifest = json.loads(manifest_bytes)
    assets = {a["name"]: a for a in release["assets"]}
    if not metadata_matches(assets.get("manifest.json", {}),
                            sha(manifest_bytes), len(manifest_bytes)):
        return False
    for chunk in manifest["onnx"]["chunks"]:
        if not metadata_matches(assets.get(chunk["file"], {}),
                                chunk["sha256"], chunk["bytes"]):
            return False
    tok = manifest["tokenizer"]
    if not metadata_matches(assets.get(tok["file"], {}), tok["sha256"]):
        return False
    parity_asset = assets.get("parity-reference.json", {})
    if not isinstance(parity_asset.get("digest"), str) or not parity_asset["digest"].startswith("sha256:"):
        return False
    raw = read_parity(repo, tag)
    if not metadata_matches(parity_asset, sha(raw), len(raw)):
        return False
    try:
        ref = json.loads(raw)
    except (ValueError, UnicodeError):
        return False
    if not isinstance(ref, dict):
        return False
    greedy = ref.get("greedy")
    return (
        ref.get("schema") == "zeref-onnx-parity-reference-v1"
        and ref.get("checkpoint_sha256") == manifest["provenance"]["checkpoint_sha256"]
        and isinstance(greedy, list) and len(greedy) == 9
        and all(isinstance(row, dict) and row.get("onnx_python_ids_equal") is True
                for row in greedy)
    )


def candidates(repo: str, step: int, call=command):
    prefix = f"{PREFIX}{step}-"
    refs = call("git", "ls-remote", "--heads", "origin", f"refs/heads/{prefix}*")
    found = {}
    for row in refs.splitlines():
        head, ref = row.split("\t", 1)
        branch = ref.removeprefix("refs/heads/")
        if re.fullmatch(re.escape(prefix) + r"\d+-\d+", branch):
            found[branch] = (head, ref)
    def ordered(rows):
        result = []
        for branch, (head, ref) in rows.items():
            run, attempt = map(int, branch.removeprefix(prefix).split("-"))
            if re.fullmatch(r"[0-9a-f]{40}", head):
                result.append((run, attempt, head, ref))
        return sorted(result, reverse=True)

    # The normal case is a retained run-scoped export ref. Only inspect
    # history if no retained ref selected a matching successful artifact.
    yield from ordered(found)
    existing = set(found)
    found = {}
    # The manifest's recent commits also identify the merged export PR even
    # if its branch was removed. This is scoped to the exact manifest path.
    commits_path = urllib.parse.quote(MANIFEST, safe="")
    recent = json.loads(call("gh", "api",
                             f"repos/{repo}/commits?sha=main&path={commits_path}&per_page=20"))
    for item in recent:
        prs = json.loads(call("gh", "api", f"repos/{repo}/commits/{item['sha']}/pulls"))
        for pr in prs:
            head = pr.get("head") or {}
            branch = head.get("ref", "")
            if (branch not in existing and pr.get("merged_at") and
                    re.fullmatch(re.escape(prefix) + r"\d+-\d+", branch) and
                    (head.get("repo") or {}).get("full_name") == repo):
                found.setdefault(branch, (head["sha"], head["sha"]))
    yield from ordered(found)


MAX_MERGE_WALK = 8


def _parents(commit: str, call) -> list[str]:
    try:
        out = call("git", "rev-parse", f"{commit}^@")
    except subprocess.CalledProcessError:
        return []
    return [line.strip() for line in out.splitlines()
            if re.fullmatch(r"[0-9a-f]{40}", line.strip())]


def select_export(repo: str, manifest: dict, call=command) -> dict:
    for run, attempt, head, ref in candidates(repo, manifest["provenance"]["training_steps"], call):
        # Deep enough for a bounded merge walk plus the export commit's parent.
        call("git", "fetch", f"--depth={MAX_MERGE_WALK + 4}", "--no-tags", "origin", ref)
        if call("git", "rev-parse", "FETCH_HEAD").strip() != head:
            raise ValueError("candidate export ref changed during verification")
        candidate = json.loads(call("git", "show", f"{head}:{MANIFEST}"))
        if not same_brain(manifest, candidate):
            continue
        source = json.loads(call("gh", "api", f"repos/{repo}/actions/runs/{run}/attempts/{attempt}"))
        if not (
            source.get("path") == EXPORT_WORKFLOW and source.get("head_branch") == "main"
            and source.get("status") == "completed" and source.get("conclusion") == "success"
        ):
            continue
        # The export branch head may carry merge-main-into-branch commits on
        # top of the true export commit (fresh-check refreshes). Walk the
        # first-parent chain through merge commits only, bounded, and require
        # exactly one commit that is the export commit: same reviewed brain,
        # only allowed files changed, and its parent is the export run's head.
        # A regular commit on top stops the walk; ambiguity fails closed.
        matches = []
        commit = head
        for _ in range(MAX_MERGE_WALK + 1):
            parents = _parents(commit, call)
            try:
                at_commit = json.loads(call("git", "show", f"{commit}:{MANIFEST}"))
            except (subprocess.CalledProcessError, ValueError):
                break
            if same_brain(manifest, at_commit):
                changes = set(call("git", "diff-tree", "--no-commit-id",
                                   "--name-only", "-r", commit).splitlines())
                if (MANIFEST in changes and changes <= ALLOWED_FILES and parents
                        and source.get("head_sha") == parents[0]):
                    matches.append(commit)
            if len(parents) < 2:
                break
            commit = parents[0]
        else:
            raise ValueError("export branch merge walk exceeded bound; refusing to guess")
        if len(matches) > 1:
            raise ValueError("multiple export commits match the reviewed pinned graph; refusing to guess")
        if not matches:
            continue
        name = f"zeref-browser-brain-export-{run}-{attempt}"
        artifacts = json.loads(call("gh", "api", f"repos/{repo}/actions/runs/{run}/artifacts?per_page=100"))
        if any(a.get("name") == name and a.get("expired") is False
               and a.get("size_in_bytes", 0) > 1_000_000 for a in artifacts["artifacts"]):
            return {"run_id": run, "artifact_name": name, "head": matches[0]}
    raise RuntimeError("no nonexpired successful export artifact matches the reviewed pinned graph")


def changed_asset_names(brain: Path, release: dict | None, manifest: dict) -> list[str]:
    names = [
        "manifest.json", "parity-reference.json", manifest["tokenizer"]["file"],
        *(c["file"] for c in manifest["onnx"]["chunks"]),
    ]
    assets = {a["name"]: a for a in release["assets"]} if release else {}
    changed = []
    for name in names:
        file = brain / name
        h = hashlib.sha256()
        size = 0
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
                size += len(block)
        if not metadata_matches(assets.get(name, {}), h.hexdigest(), size):
            changed.append(str(file))
    return changed


def prepare(repo: str, output: Path) -> None:
    pin = json.loads(Path(PIN).read_text())
    raw = Path(MANIFEST).read_bytes()
    manifest = json.loads(raw)
    if not pin_matches(pin, manifest):
        result = {"mode": "wait", "reason": "reviewed manifest has not reached current pin"}
    else:
        tag = f"zeref-browser-brain-{pin['training_steps']}"
        release = release_info(repo, tag)
        if release_current(repo, tag, release, raw):
            result = {"mode": "current", "reason": "exact release assets and 9/9 parity already published"}
        else:
            result = {"mode": "release", **select_export(repo, manifest)}
    print(json.dumps(result, sort_keys=True))
    with output.open("a") as stream:
        stream.write(f"release_needed={'true' if result['mode'] == 'release' else 'false'}\n")
        stream.write(f"run_id={result.get('run_id', '')}\n")
        stream.write(f"artifact_name={result.get('artifact_name', '')}\n")


def unchanged_main(repo: str) -> None:
    for path in (PIN, MANIFEST):
        remote = command("gh", "api", f"repos/{repo}/contents/{path}?ref=main", "--jq", ".sha").strip()
        local = command("git", "hash-object", path).strip()
        if remote != local:
            raise RuntimeError(f"{path} moved on main; restart scheduled release from current main")


def verify_and_publish(repo: str, root: Path) -> None:
    pin = json.loads(Path(PIN).read_text())
    raw = Path(MANIFEST).read_bytes()
    manifest = json.loads(raw)
    if not pin_matches(pin, manifest):
        raise RuntimeError("pin changed before publication")
    if not same_brain(manifest, json.loads((root / "manifest.json").read_text())):
        raise RuntimeError("downloaded artifact is not the reviewed pinned brain")
    # Verify original artifact first, including all nine parity rows.
    verify_export(root)
    # A ledger-only reviewed change is allowed; the exact graph stays fixed.
    (root / "manifest.json").write_bytes(raw)
    receipt = verify_export(root)
    tag = f"zeref-browser-brain-{pin['training_steps']}"
    release = release_info(repo, tag)
    files = changed_asset_names(root, release, manifest)
    unchanged_main(repo)
    if files and release is None:
        command("gh", "release", "create", tag, *files, "--repo", repo, "--title",
                f"Zeref browser brain - pin step {pin['training_steps']}",
                "--notes", f"Verified checkpoint {pin['checkpoint_sha256']}; ONNX {receipt['onnx_sha256']}; parity 9/9.")
    elif files:
        command("gh", "release", "upload", tag, *files, "--clobber", "--repo", repo)
    else:
        print("all release asset digests already match; no upload")
    actual = release_info(repo, tag)
    if not release_current(repo, tag, actual, raw):
        raise RuntimeError("published release failed readback digest and parity verification")
    print(json.dumps({"release": tag, "uploaded_files": len(files), **receipt}, sort_keys=True))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("prepare", "publish"))
    p.add_argument("--repo", required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--brain", type=Path)
    args = p.parse_args()
    if args.mode == "prepare":
        if args.output is None:
            p.error("--output is required")
        prepare(args.repo, args.output)
    else:
        if args.brain is None:
            p.error("--brain is required")
        verify_and_publish(args.repo, args.brain)


if __name__ == "__main__":
    main()
