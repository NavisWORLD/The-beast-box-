"""Exercise the actual bounded checkout entry point without remote writes."""
import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "zeref_onyxx_checkout.sh"


def run_checked(tmp_path, lookups, clones, wrong_branch=False):
    bin_path = tmp_path / "bin"
    bin_path.mkdir()
    log = tmp_path / "calls"
    fake = bin_path / "git"
    fake.write_text("""#!/usr/bin/env python3
import os, sys
from pathlib import Path
log = Path(os.environ["CALLS"])
calls = log.read_text().splitlines() if log.exists() else []
cmd = sys.argv[1]
log.write_text("\\n".join(calls + [cmd]) + "\\n")
if cmd == "ls-remote":
    sys.exit(int(os.environ["LOOKUPS"].split(",")[calls.count(cmd)]))
if cmd == "clone":
    dest = Path(sys.argv[-1]); dest.mkdir()
    (dest / "attempt").write_text(str(calls.count(cmd)))
    sys.exit(int(os.environ["CLONES"].split(",")[calls.count(cmd)]))
if cmd == "-C":
    print("wrong" if os.environ["WRONG_BRANCH"] == "1" else "zeref-onyxx-layer")
    sys.exit(0)
sys.exit(99)
""")
    fake.chmod(0o755)
    sleep = bin_path / "sleep"
    sleep.write_text("#!/bin/sh\\nexit 0\\n".replace("\\n", "\n"))
    sleep.chmod(0o755)
    env = {**os.environ, "PATH": str(bin_path) + ":" + os.environ["PATH"],
           "CALLS": str(log), "LOOKUPS": lookups, "CLONES": clones,
           "WRONG_BRANCH": str(int(wrong_branch))}
    dest = tmp_path / "onyxx-data"
    p = subprocess.run(["bash", str(SCRIPT), "mock://remote", "zeref-onyxx-layer", str(dest)],
                       env=env, capture_output=True, text=True, timeout=15)
    assert not list(tmp_path.glob("onyxx-data.checkout.*"))
    return p, dest, log.read_text().splitlines()


def test_retry_after_timeout_without_partial_checkout(tmp_path):
    p, dest, calls = run_checked(tmp_path, "124,0", "124,0")
    assert p.returncode == 0 and (dest / "attempt").read_text() == "1"
    assert calls == ["ls-remote", "ls-remote", "clone", "clone", "-C"]


def test_remote_error_never_means_absent(tmp_path):
    p, dest, calls = run_checked(tmp_path, "128,124,128", "")
    assert p.returncode == 1 and not dest.exists()
    assert calls == ["ls-remote"] * 3


def test_confirmed_missing_branch_only(tmp_path):
    p, dest, calls = run_checked(tmp_path, "128,2", "")
    assert p.returncode == 2 and not dest.exists()
    assert calls == ["ls-remote"] * 2


def test_failed_clone_does_not_initialize(tmp_path):
    p, dest, calls = run_checked(tmp_path, "0", "124,128,124")
    assert p.returncode == 1 and not dest.exists()
    assert calls == ["ls-remote"] + ["clone"] * 3


def test_wrong_branch_never_becomes_append_base(tmp_path):
    p, dest, calls = run_checked(tmp_path, "0", "0", True)
    assert p.returncode == 1 and not dest.exists()
    assert calls == ["ls-remote", "clone", "-C"]


def test_real_local_git_checkout(tmp_path):
    src = tmp_path / "source"
    src.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "zeref-onyxx-layer", str(src)], check=True)
    (src / "ledger.jsonl").write_text('{"tick":1}\n')
    subprocess.run(["git", "-C", str(src), "add", "ledger.jsonl"], check=True)
    subprocess.run(["git", "-C", str(src), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"], check=True)
    dest = tmp_path / "checkout"
    p = subprocess.run(["bash", str(SCRIPT), src.as_uri(), "zeref-onyxx-layer", str(dest)],
                       capture_output=True, text=True, timeout=15)
    assert p.returncode == 0, p.stderr
    assert (dest / "ledger.jsonl").read_bytes() == (src / "ledger.jsonl").read_bytes()
    src_head = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"])
    dst_head = subprocess.check_output(["git", "-C", str(dest), "rev-parse", "HEAD"])
    assert src_head == dst_head
