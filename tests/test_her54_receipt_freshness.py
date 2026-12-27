import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from her54_receipt_freshness import check_receipt  # noqa: E402

NOW = datetime(2026, 12, 20, 7, 0, tzinfo=timezone.utc)


def receipt(age_s=600, phase="PASS", step=700_830_000, prev=700_720_000):
    return {
        "generated_at_utc": (NOW - timedelta(seconds=age_s)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "phase2": {"status": phase},
        "spark_live_step": step,
        "spark_prev_step": prev,
    }


def test_fresh_passing_advancing_receipt_is_ok():
    result = check_receipt(receipt(), NOW)
    assert result["ok"] is True
    assert result["label"] == "FRESH"
    assert result["age_s"] == 600


def test_stale_receipt_fails_closed():
    result = check_receipt(receipt(age_s=3 * 3600), NOW)
    assert result["ok"] is False
    assert result["label"] == "STALE"
    assert any("stale" in p for p in result["problems"])


def test_non_pass_phase_fails():
    result = check_receipt(receipt(phase="FAIL"), NOW)
    assert result["ok"] is False


def test_spark_not_advancing_fails():
    result = check_receipt(receipt(step=100, prev=100), NOW)
    assert result["ok"] is False
    assert any("not advancing" in p for p in result["problems"])


def test_missing_timestamp_fails_not_invented():
    bad = receipt()
    del bad["generated_at_utc"]
    result = check_receipt(bad, NOW)
    assert result["ok"] is False
    assert result["age_s"] is None



def test_her54_pass_does_not_make_stale_runner_serve():
    old = receipt(age_s=600)
    old["spark_live_step_at"] = old["generated_at_utc"]
    result = check_receipt(old, NOW)
    assert result["ok"] is True
    assert result["runner_serving_fresh"] is False
    assert result["runner_serving_age_s"] == 600
    fresh = receipt(age_s=479)
    fresh["spark_live_step_at"] = fresh["generated_at_utc"]
    assert check_receipt(fresh, NOW)["runner_serving_fresh"] is True
    assert check_receipt(receipt(), NOW)["runner_serving_fresh"] is False


def test_independent_checkpoint_proves_runner_between_receipts():
    # Receipt step timestamp is 600s old (600s publish cadence) but the
    # independent checkpoint is 120s old: runner serving is FRESH under
    # the unchanged 480s bound.
    old = receipt(age_s=600)
    old["spark_live_step_at"] = old["generated_at_utc"]
    checkpoint = {
        "schema": "zeref-runner-checkpoint/v1",
        "source": "forever-checkpoint",
        "label": "RECORDED-derived",
        "live_step": old["spark_live_step"] + 10000,
        "step_at": (NOW - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_utc": (NOW - timedelta(seconds=110)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "state_sha256": "a" * 64,
    }
    result = check_receipt(old, NOW, checkpoint=checkpoint)
    assert result["runner_serving_fresh"] is True
    assert result["runner_serving_age_s"] == 120
    assert result["runner_checkpoint_transport"] is True
    stale = dict(checkpoint)
    stale["step_at"] = (NOW - timedelta(seconds=481)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert check_receipt(old, NOW, checkpoint=stale)["runner_serving_fresh"] is False
    regressed = dict(checkpoint, live_step=old["spark_live_step"] - 1)
    assert check_receipt(old, NOW, checkpoint=regressed)["runner_serving_fresh"] is False
