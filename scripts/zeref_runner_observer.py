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
import time

from scripts.zeref_spark_forever import valid_checkpoint, one_writer, _write_json_atomic, CHECKPOINT_SCHEMA
from scripts.zeref_spark_live_bridge import default_state_path
from scripts.zeref_spark_receipt_bridge import (
    STEP_BRANCH, STEP_PATH, STEP_REPO, STEP_SCHEMA, normalized_checkpoint, legacy_checkpoint_shape,
)


def observe(path, previous=None, now=None):
    with path.open("rb") as f:
        raw = f.read(8193)
    state = json.loads(raw)
    if len(raw) > 8192 or not valid_checkpoint(state):
        raise ValueError("malformed state")
    # Legacy state is resumable but cannot prove its checkpoint clock.
    if state.get("schema") != CHECKPOINT_SCHEMA:
        return None
    at = datetime.fromisoformat(state["checkpoint_at_utc"].replace("Z", "+00:00"))
    now = now or datetime.now(timezone.utc)
    row = dict(schema=STEP_SCHEMA, source="forever-checkpoint", label="RECORDED-derived",
               state_sha256=hashlib.sha256(raw).hexdigest(), live_step=state["t"],
               step_at=at.isoformat(), generated_at_utc=now.isoformat(),
               clock_source="checkpoint_payload", checkpoint_sha256=state["checkpoint_sha256"],
               parent_state_sha256=previous.get("state_sha256") if previous else None,
               pin_scope="pin-independent-runner")
    valid = normalized_checkpoint(row, now)
    if not valid or not valid["fresh"]:
        return None
    if previous is not None:
        prior = normalized_checkpoint(previous, now) or legacy_checkpoint_shape(previous, now)
        if not prior or row["live_step"] < prior["live_step"]:
            raise ValueError("invalid parent or checkpoint regression")
        if row["live_step"] == prior["live_step"]:
            if row["state_sha256"] != prior["state_sha256"]:
                raise ValueError("same step with changed state")
            return None
        if at <= datetime.fromisoformat(prior["step_at"].replace("Z", "+00:00")):
            raise ValueError("non-monotone time")
    return row


PUBLISH_INTERVAL_SECONDS = 120
PUBLICATION_BUDGET_SECONDS = 90


def publish(worktree, state_path):
    started = time.monotonic()
    def git(*args):
        remaining = PUBLICATION_BUDGET_SECONDS - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("runner publication exceeded budget")
        return subprocess.check_output(["git", "-C", str(worktree), *args],
                                       text=True, timeout=min(20, remaining)).strip()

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
        # Do not report a published receipt until the official ref agrees.
        # A bounded retry covers replication; never dispatch another writer.
        expected = git("rev-parse", "HEAD")
        for attempt in range(5):
            tip = git("ls-remote", "origin", f"refs/heads/{STEP_BRANCH}").split()
            if tip and tip[0] == expected:
                return row
            if attempt < 4:
                time.sleep(2)
        raise RuntimeError("runner receipt publication not confirmed")


def watch(worktree, state_path):
    """One read-only observer loop. The actual runner is never launched here."""
    gitdir = subprocess.check_output(
        ["git", "-C", str(worktree), "rev-parse", "--absolute-git-dir"],
        text=True, timeout=20).strip()
    with one_writer(gitdir + "/runner-observer-loop"):
        deadline = time.monotonic()
        while True:
            try:
                row = publish(worktree, state_path)
                print(json.dumps({"status": "PUBLISHED" if row else "NO_ADVANCING_ATTESTED_STATE",
                                  "receipt": row}, sort_keys=True), flush=True)
            except (OSError, TimeoutError, subprocess.SubprocessError) as exc:
                print(json.dumps({"status": "PUBLICATION_FAILED", "error": type(exc).__name__}),
                      flush=True)
            # An integrity failure (ValueError or RuntimeError) is not retried
            # blindly. A supervisor/operator must inspect the exact cause.
            deadline += PUBLISH_INTERVAL_SECONDS
            deadline = max(deadline, time.monotonic())
            time.sleep(max(0, deadline - time.monotonic()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-worktree", type=Path, help="opt in to publish on the dedicated branch")
    parser.add_argument("--watch", action="store_true", help="single read-only 120s observer loop")
    args = parser.parse_args()
    path = default_state_path()
    if args.watch:
        if not args.publish_worktree:
            parser.error("--watch needs --publish-worktree")
        watch(args.publish_worktree, path)
    else:
        result = publish(args.publish_worktree, path) if args.publish_worktree else observe(path)
        print(json.dumps(result, sort_keys=True))
