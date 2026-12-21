"""Contract for the chained Onyxx keep-alive.

It only dispatches the existing Onyxx layer workflow when that layer
is late against its own 900 second stale bound. It writes nothing
and holds no secrets. Text-level checks only.
"""
from pathlib import Path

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
    assert "-gt 600" in TEXT
    for other in ("zeref-diary-loop.yml", "zeref-appetite-loop.yml",
                  "zeref-self-study.yml", "zeref-spark-loop.yml"):
        assert f"gh workflow run {other}" not in TEXT
    assert "\u2014" not in TEXT


def test_pr_contract_runs_do_not_mask_a_stale_cycle():
    assert "--branch main" in TEXT
    assert 'select(.event != "pull_request")' in TEXT
