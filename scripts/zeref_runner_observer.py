"""Read one *existing* forever state, write a public counter only.

Run every 120 s on the box with an isolated checkout of the data branch.
No runner launch, no state writes, no model or private state publication.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

from scripts.zeref_spark_forever import valid_checkpoint, one_writer, _write_json_atomic
from scripts.zeref_spark_live_bridge import default_state_path
from scripts.zeref_spark_receipt_bridge import (
    STEP_BRANCH, STEP_PATH, STEP_REPO, STEP_SCHEMA, normalized_checkpoint,
)


def observe(path, previous=None, now=None):
    with path.open("rb") as f:
        raw = f.read(8193)
        at = datetime.fromtimestamp(os.fstat(f.fileno()).st_mtime, timezone.utc)
    state = json.loads(raw)
    if len(raw) > 8192 or not valid_checkpoint(state):
        raise ValueError("malformed state")
    now = now or datetime.now(timezone.utc)
    row = dict(schema=STEP_SCHEMA, source="forever-checkpoint", label="RECORDED-derived",
               state_sha256=hashlib.sha256(raw).hexdigest(), live_step=state["t"],
               step_at=at.isoformat(), generated_at_utc=now.isoformat())
    valid = normalized_checkpoint(row, now)
    if not valid or not valid["fresh"]:
        return None
    if previous is not None:
        prior = normalized_checkpoint(previous, now)
        if not prior or row["live_step"] < prior["live_step"]:
            raise ValueError("invalid parent or checkpoint regression")
        if row["live_step"] == prior["live_step"]:
            if row["state_sha256"] != prior["state_sha256"]:
                raise ValueError("same step with changed state")
            return None
        if at <= datetime.fromisoformat(prior["step_at"].replace("Z", "+00:00")):
            raise ValueError("non-monotone time")
    return row


def publish(worktree, state_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(worktree), *args],
                                       text=True, timeout=20).strip()

    urls = {f"https://github.com/{STEP_REPO}", f"git@github.com:{STEP_REPO}"}
    if (git("branch", "--show-current") != STEP_BRANCH or
            git("remote", "get-url", "--push", "origin").removesuffix(".git") not in urls):
        raise ValueError("requires isolated data branch and official remote")
    lock = git("rev-parse", "--absolute-git-dir") + "/publish-checkpoint"
    with one_writer(lock):
        if git("status", "--porcelain"):
            raise ValueError("dirty data checkout")
        git("pull", "--ff-only", "origin", STEP_BRANCH)
        target = worktree / STEP_PATH
        if target.is_symlink() or target.parent.is_symlink():
            raise ValueError("unexpected target")
        prior = json.loads(target.read_bytes()) if target.exists() else None
        row = observe(state_path, prior)
        if row:
            target.parent.mkdir(exist_ok=True)
            _write_json_atomic(str(target), row)
            git("add", "--", STEP_PATH)
            git("commit", "-m", "Runner counter [skip ci]", "--", STEP_PATH)
        # A retry also finishes a previously committed interrupted push.
        git("push", "origin", f"HEAD:refs/heads/{STEP_BRANCH}")
        return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-worktree", type=Path, help="opt in to publish on the dedicated branch")
    args = parser.parse_args()
    path = default_state_path()
    result = publish(args.publish_worktree, path) if args.publish_worktree else observe(path)
    print(json.dumps(result, sort_keys=True))
