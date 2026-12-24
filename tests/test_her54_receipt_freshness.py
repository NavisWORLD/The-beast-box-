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
