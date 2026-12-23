"""Contract for the HER54 receipt artifact publisher.

The publish workflow calls scripts/publish_her54_receipt.py. That file
was missing on main, so the workflow could never produce its artifact.
These checks pin the receipt shape and the honesty bounds without
running the full 7000 step measurement in this test.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from publish_her54_receipt import GATE_MAP, build_receipt  # noqa: E402

MEASUREMENT = {
    "seed": 7,
    "burn_in_steps": 2000,
    "measurement_steps": 5000,
    "dt": 0.01,
    "noise_sigma": 0.003,
    "polarity_snapshot_8": [0.1] * 8,
    "energy_first_500_mean": 1.6,
    "energy_last_500_mean": 0.8,
    "energy_delta": 0.8,
    "energy_gate_limit": 1.5,
    "breathing_last_1000_mean": 0.6,
    "H54_final": 3.5,
    "H54_max_theoretical": 3.988984046564274,
    "H8_final": 1.8,
    "H8_max_theoretical": 2.0794415416798357,
    "condition54_max_abs": 1.4,
    "condition54_gate_limit": 10.0,
}
CHECKS = {key: True for keys in GATE_MAP.values() for key in keys}


def _receipt(checks=None):
    return build_receipt(
        MEASUREMENT,
        CHECKS if checks is None else checks,
        generated_at="2026-12-20T17:00:00Z",
        source_sha="a" * 40,
        tested_sha="a" * 40,
        run_id="123",
        repository="NavisWORLD/The-beast-box-",
    )


def test_workflow_script_exists_and_receipt_is_honest():
    workflow = (ROOT / ".github/workflows/publish-zeref-live.yml").read_text()
    assert "python scripts/publish_her54_receipt.py" in workflow
    assert (ROOT / "scripts/publish_her54_receipt.py").is_file()
    receipt = _receipt()
    assert receipt["schema"] == "onyxx-her54-receipt/v1"
    assert receipt["phase2"]["status"] == "PASS"
    assert set(receipt["phase2"]["gates"]) == set(GATE_MAP)
    assert all(v == "PASS" for v in receipt["phase2"]["gates"].values())
    # No forever runner step is observed in Actions, so none is claimed.
    assert "spark_live_step" not in receipt
    assert "spark_prev_step" not in receipt
    assert "classical simulation" in receipt["source"]
    assert "rawrphos-public-pin.json" in receipt["governance"]
    assert "50,864" not in receipt["governance"]
    assert "\u2014" not in str(receipt)


def test_failed_check_fails_the_receipt_status():
    checks = dict(CHECKS, energy_delta=False)
    receipt = _receipt(checks)
    assert receipt["phase2"]["status"] == "FAIL"
    assert receipt["phase2"]["gates"]["P2-G1"] == "FAIL"


def test_publisher_distinguishes_standalone_dispatch_from_marathon_call():
    workflow = (ROOT / ".github/workflows/publish-zeref-live.yml").read_text()
    assert 'GITHUB_WORKFLOW" = "Publish Zeref HER54 receipt artifact"' in workflow
    assert "exact current main" in workflow
    marathon = (ROOT / ".github/workflows/her54-marathon.yml").read_text()
    assert "uses: ./.github/workflows/publish-zeref-live.yml" in marathon
