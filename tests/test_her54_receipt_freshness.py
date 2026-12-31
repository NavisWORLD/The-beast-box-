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


def test_watchdog_uses_independent_verified_source_without_renewing_her54(monkeypatch, capsys):
    import json
    import scripts.her54_receipt_freshness as watchdog
    import scripts.zeref_spark_receipt_bridge as bridge
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    old = receipt(age_s=600)
    old["generated_at_utc"] = (now - timedelta(seconds=600)).isoformat()
    old["spark_live_step_at"] = old["generated_at_utc"]
    independent = {
        "schema": bridge.STEP_SCHEMA, "source": "forever-checkpoint",
        "label": "RECORDED-derived", "clock_source": "checkpoint_payload",
        "pin_scope":"pin-independent-runner", "checkpoint_sha256":"b"*64,
        "state_sha256":"c"*64, "parent_state_sha256":"d"*64,
        "transport":{"method":"github_checkpoint_blob_verified","source_commit":"a"*40,
                     "source_blob_sha":"b"*40,"source_bytes_sha256":"c"*64},
        "live_step": old["spark_live_step"]+1,
        "step_at":(now-timedelta(seconds=100)).isoformat(),
        "generated_at_utc":(now-timedelta(seconds=99)).isoformat(),
    }
    monkeypatch.setattr(bridge, "fetch_public_receipt", lambda **kw: old)
    monkeypatch.setattr(bridge, "fetch_checkpoint", lambda **kw: bridge.normalized_checkpoint(independent))
    assert watchdog.main(["--require-runner-serving"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["runner_serving_source"] == "forever-checkpoint"
    assert result["age_s"] >= 600 and result["runner_serving_age_s"] < 101
    monkeypatch.setattr(bridge, "fetch_checkpoint", lambda **kw: None)
    assert watchdog.main(["--require-runner-serving"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["runner_serving_status"] == "STALE"
    assert result["independent_checkpoint_status"] == "UNAVAILABLE"


def test_independent_checkpoint_proves_runner_between_receipts():
    from scripts import zeref_spark_receipt_bridge as bridge
    old = receipt(age_s=600)
    old["spark_live_step_at"] = old["generated_at_utc"]
    checkpoint = {"schema":bridge.STEP_SCHEMA,"source":"forever-checkpoint",
                  "label":"RECORDED-derived","clock_source":"checkpoint_payload",
                  "pin_scope":"pin-independent-runner","checkpoint_sha256":"b"*64,
                  "state_sha256":"a"*64,"parent_state_sha256":"c"*64,
                  "live_step":old["spark_live_step"]+10000,
                  "step_at":(NOW-timedelta(seconds=120)).isoformat(),
                  "generated_at_utc":(NOW-timedelta(seconds=110)).isoformat(),
                  "transport":{"method":"github_checkpoint_blob_verified","source_commit":"a"*40,
                               "source_blob_sha":"b"*40,"source_bytes_sha256":"c"*64}}
    result=check_receipt(old,NOW,checkpoint=checkpoint)
    assert result["runner_serving_fresh"] is True
    assert result["runner_serving_age_s"]==120
    assert result["runner_checkpoint_transport"] is True
    assert check_receipt(old,NOW,checkpoint={**checkpoint,"step_at":(NOW-timedelta(seconds=481)).isoformat()})["runner_serving_fresh"] is False
    assert check_receipt(old,NOW,checkpoint={**checkpoint,"live_step":old["spark_live_step"]-1})["runner_serving_fresh"] is False
    assert check_receipt(old,NOW,checkpoint={**checkpoint,"transport":None})["runner_serving_fresh"] is False


def test_same_runner_step_keeps_verified_clock_even_when_carrier_is_newer():
    from scripts import zeref_spark_receipt_bridge as bridge
    carrier = receipt(age_s=30)
    carrier["schema"] = "onyxx-her54-receipt/v1"
    carrier["spark_live_step_at"] = carrier["generated_at_utc"]
    for age in (479, 481, 1801):
        checkpoint = {
            "schema": bridge.STEP_SCHEMA, "source": "forever-checkpoint",
            "label": "RECORDED-derived", "clock_source": "checkpoint_payload",
            "pin_scope": "pin-independent-runner", "checkpoint_sha256": "b"*64,
            "state_sha256": "a"*64, "parent_state_sha256": "c"*64,
            "live_step": carrier["spark_live_step"],
            "step_at": (NOW-timedelta(seconds=age)).isoformat(),
            "generated_at_utc": (NOW-timedelta(seconds=age-1)).isoformat(),
            "transport": {"method": "github_checkpoint_blob_verified",
                          "source_commit": "a"*40, "source_blob_sha": "b"*40,
                          "source_bytes_sha256": "c"*64},
        }
        result = check_receipt(carrier, NOW, checkpoint=checkpoint)
        assert result["runner_serving_source"] == "forever-checkpoint"
        assert result["runner_serving_age_s"] == age
        assert result["runner_serving_fresh"] is (age <= 480)
        assert result["age_s"] == 30


def test_incomplete_verified_carrier_is_diagnostic_only_not_serving():
    import base64
    import hashlib
    import json
    from io import BytesIO
    from scripts import zeref_spark_receipt_bridge as bridge

    original = receipt(age_s=10000)
    original.update(schema="onyxx-her54-receipt/v1")
    del original["spark_live_step"]
    del original["spark_prev_step"]
    raw = json.dumps(original).encode()
    commit = "a" * 40
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

    def opener(request, timeout):
        if request.full_url.endswith("/git/ref/heads/main"):
            payload = {"object": {"type": "commit", "sha": commit}}
        else:
            assert request.full_url.endswith("?ref=" + commit)
            payload = {"encoding": "base64", "type": "file", "size": len(raw),
                       "sha": blob, "content": base64.b64encode(raw).decode()}
        return BytesIO(json.dumps(payload).encode())

    # Incomplete carriers are still rejected by both regular serving paths.
    assert bridge.fetch_public_receipt(now=NOW, opener=opener) is None
    assert bridge.fetch_public_receipt(now=NOW, opener=opener, raw_receipt=True) is None
    diagnostic = bridge.fetch_public_receipt(now=NOW, opener=opener,
                                              raw_receipt=True, diagnostic_only=True)
    assert diagnostic["diagnostic_only"] is True
    assert diagnostic["transport"]["source_blob_sha"] == blob
    assert bridge.spark_receipt_from_her54(diagnostic, now=NOW) is None
    result = check_receipt(diagnostic, NOW)
    assert result["age_s"] == 10000 and result["phase2_status"] == "PASS"
    assert result["label"] == "STALE" and result["ok"] is False
    assert result["runner_serving_fresh"] is False
    assert result["runner_serving_status"] == "ABSENT"


def test_malformed_step_and_phase_never_pass_diagnostic():
    for step in (True, -1, 1.5, 2**53):
        result = check_receipt(receipt(step=step), NOW)
        assert not result["ok"] and not result["runner_serving_fresh"]
    assert not check_receipt({**receipt(), "phase2": "PASS"}, NOW)["ok"]
