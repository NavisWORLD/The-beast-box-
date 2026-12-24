"""Injector receipts, sensor inbox, and one-chain state sync."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import zeref_appetite_loop as A  # noqa: E402
import zeref_sensor_inbox as I  # noqa: E402
import zeref_spark_receipt_bridge as B  # noqa: E402
import zeref_state_sync as S  # noqa: E402

NOW = datetime(2026, 12, 19, 20, 15, tzinfo=timezone.utc)


def her54(step=691190000, at="2026-12-19T20:09:21Z", status="PASS"):
    return {"schema": "onyxx-her54-receipt/v1",
            "phase2": {"status": status},
            "spark_live_step": step,
            "spark_live_step_at": at,
            "generated_at_utc": at}


def test_spark_receipt_fresh_labeled_not_applied():
    r = B.spark_receipt_from_her54(her54(), now=NOW)
    assert r["live_step"] == 691190000
    assert r["source"] == "her54-receipt"
    assert r["fresh"] is True and r["stale"] is False
    assert r["applied"] is False
    assert 300 < r["age_s"] < 400


def test_spark_receipt_stale_honest_and_never_advanced():
    r = B.spark_receipt_from_her54(
        her54(at="2026-12-19T18:00:00Z"), now=NOW)
    assert r["stale"] is True and r["fresh"] is False
    assert r["live_step"] == 691190000


def test_spark_receipt_rejects_bad_receipts():
    assert B.spark_receipt_from_her54(her54(status="FAIL"), now=NOW) is None
    assert B.spark_receipt_from_her54(her54(step=-1), now=NOW) is None
    assert B.spark_receipt_from_her54({"schema": "x"}, now=NOW) is None
    assert B.spark_receipt_from_her54(None, now=NOW) is None


def test_appetite_consumes_spark_receipt_and_stamps_ts():
    receipt = B.spark_receipt_from_her54(her54(), now=NOW)
    record, state = A.run_cycle(A.initial_state(), spark_receipt=receipt)
    assert record["spark_live"]["source"] == "her54-receipt"
    assert record["spark_live"]["live_step"] == 691190000
    assert record["spark_live"]["applied"] is False
    assert record["ts"].endswith("Z")
    assert state["last_cycle_ts"] == record["ts"]


def test_state_sync_merges_to_one_chain_union_consumed():
    a = {"tick": 41, "ledger": [], "consumed_study_event_ids": ["e1"],
         "consumed_study_event_hashes": ["h1"]}
    b = {"tick": 99, "ledger": [], "consumed_study_event_ids": ["e1", "e2"],
         "consumed_study_event_hashes": ["h1", "h2"],
         "onyxx": {"injector_last_step": 606100000},
         "her54_state": {"x": 1}}
    merged = S.merge_states(a, b)
    assert merged["tick"] == 99
    assert merged["consumed_study_event_ids"] == ["e1", "e2"]
    assert merged["consumed_study_event_hashes"] == ["h1", "h2"]
    assert merged["onyxx"]["injector_last_step"] == 606100000
    assert merged["her54_state"] == {"x": 1}
    # Symmetric: order does not matter, no history rewound.
    assert S.merge_states(b, a)["tick"] == 99


def summary_body():
    payload = {"schema": "beastbox-onyxx-sensors-v1",
               "sight": {"brightness": 0.5, "hue": 0.2, "motion": 0.1,
                         "gazeX": 0.0, "gazeY": 0.0, "label": "MEASURED"},
               "sound": None, "world": None,
               "optin": {"sight": True, "sound": False}}
    return "```json\n" + json.dumps(payload) + "\n```"


def test_sensor_inbox_accepts_measured_numbers_only():
    inbox = I.build_inbox(summary_body(), now=NOW)
    assert inbox["schema"] == "zeref-sensor-inbox/v1"
    assert inbox["summary"]["sight"]["label"] == "MEASURED"
    assert len(inbox["payload_sha256"]) == 64


def test_sensor_inbox_rejects_strings_and_consent_off():
    bad = summary_body().replace("0.5", '"bright"')
    assert I.build_inbox(bad, now=NOW) is None
    off = summary_body().replace('"sight": true', '"sight": false')
    assert I.build_inbox(off, now=NOW) is None
