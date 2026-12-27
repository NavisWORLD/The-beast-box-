"""Contract for the chained Onyxx keep-alive.

It only dispatches the existing Onyxx layer workflow when that layer
is late against the existing 300 second expected cadence and the
480 second signal transport bound. It writes nothing
and holds no secrets. Text-level checks only.
"""
from pathlib import Path
import re
import subprocess

TEXT = (Path(__file__).resolve().parents[1]
        / ".github/workflows/zeref-onyxx-keepalive.yml").read_text()


def test_chained_with_concurrency_and_an_hourly_cron_watchdog():
    # Concurrency lives on the loop job, not the workflow: a schedule
    # run must pass the gate job first so an hourly cron cannot cancel
    # the dispatched successor waiting in the single pending slot.
    assert "group: zeref-onyxx-keepalive\n      cancel-in-progress: false" in TEXT
    assert "gate:" in TEXT and "needs: gate" in TEXT
    assert "needs.gate.outputs.proceed" in TEXT
    assert "fails" in TEXT and "-ge 15" in TEXT  # repeated failures fail visibly
    assert "- cron: '31 * * * *'" in TEXT and "workflow_dispatch:" in TEXT
    assert "gh workflow run zeref-onyxx-keepalive.yml" in TEXT
    assert "timeout-minutes: 345" in TEXT


def test_only_dispatches_the_existing_onyxx_layer_and_never_writes():
    assert "permissions:\n  actions: write\n  contents: read\n" in TEXT
    assert "secrets." not in TEXT
    assert "git push" not in TEXT and "git commit" not in TEXT
    assert "gh workflow run zeref-onyxx-layer.yml" in TEXT
    assert '"$age" -ge 240' in TEXT
    assert "sleep 60" in TEXT
    assert "240 + 60" in TEXT
    for other in ("zeref-diary-loop.yml", "zeref-appetite-loop.yml",
                  "zeref-self-study.yml", "zeref-spark-loop.yml"):
        assert f"gh workflow run {other}" not in TEXT
    assert "\u2014" not in TEXT


def test_pr_contract_runs_do_not_mask_a_stale_cycle():
    assert "--branch main" in TEXT
    assert 'select(.event != "pull_request")' in TEXT


def test_dispatch_decision_uses_real_age_and_active_status():
    """Run the exact workflow predicate without dispatching anything."""
    match = re.search(r"(?ms)^ *should_dispatch\(\) \{.*?^ *\}", TEXT)
    assert match
    predicate = match.group()
    for age, status, expected in [
        (239, "completed", False), (240, "completed", True),
        (301, "completed", True), (1000, "queued", False),
        (1000, "in_progress", False), (1000, "waiting", False),
        ("invalid", "completed", False),
    ]:
        run = subprocess.run(["bash", "-c", predicate + '\nshould_dispatch "$1" "$2"',
                              "test", str(age), status], capture_output=True)
        assert (run.returncode == 0) is expected, (age, status, run.stderr)
    assert 'should_dispatch "$age" "$status"' in TEXT
    assert 'map(select(.status != "completed"))' in TEXT
    assert "no duplicate dispatch" in TEXT
    assert 240 + 60 < 480
