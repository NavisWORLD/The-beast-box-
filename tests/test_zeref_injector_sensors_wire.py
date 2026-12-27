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
    assert merged["merge_loss"]["discarded_study_event_hashes"] == []
    assert merged["merge_loss"]["discarded_study_event_ids"] == []


def test_state_sync_fork_receipts_discarded_study_event():
    # Fork: the lower tick side consumed a study event the higher tick
    # base never saw. The union marks it consumed (exactly-once), but the
    # base weights do not carry that update, so merge_loss must name the
    # discarded hash and must not claim the update was applied.
    lower = {"tick": 41, "weights": [[9.0]],
             "ledger": [{"payload": {"study_hash": "h-lost"}}],
             "consumed_study_event_ids": ["e-lost"],
             "consumed_study_event_hashes": ["h-lost"]}
    higher = {"tick": 99, "weights": [[1.0]], "ledger": [],
              "consumed_study_event_ids": ["e-kept"],
              "consumed_study_event_hashes": ["h-kept"]}
    for merged in (S.merge_states(lower, higher),
                   S.merge_states(higher, lower)):
        assert merged["tick"] == 99
        assert merged["weights"] == [[1.0]]
        assert merged["consumed_study_event_hashes"] == ["h-kept", "h-lost"]
        loss = merged["merge_loss"]
        assert loss["discarded_study_event_hashes"] == ["h-lost"]
        assert loss["discarded_study_event_ids"] == ["e-lost"]
        assert loss["weight_update_applied"] is False
        assert loss["base_tick"] == 99
        assert loss["source_ticks"] == [41, 99]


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


def test_public_runner_fetch_verifies_commit_blob_and_preserves_original_age(tmp_path):
    import base64
    import hashlib
    import io
    commit = "a"*40
    raw = json.dumps(her54()).encode()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    def opener(req, timeout):
        if req.full_url.endswith("/git/ref/heads/main"):
            return io.BytesIO(json.dumps({"object": {"sha": commit, "type": "commit"}}).encode())
        assert req.full_url.endswith("?ref="+commit)
        assert req.headers["Authorization"] == "Bearer test-token"
        return io.BytesIO(json.dumps({"type": "file", "encoding": "base64",
            "size": len(raw), "sha": blob, "content": base64.b64encode(raw).decode()}).encode())
    result = B.fetch_public_receipt(now=NOW, opener=opener, token="test-token")
    assert result["transport"]["source_commit"] == commit
    assert result["transport"]["source_blob_sha"] == blob
    assert result["transport"]["source_bytes_sha256"] == hashlib.sha256(raw).hexdigest()
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(result))
    later = B.read_spark_receipt(path, now=NOW + timedelta(seconds=200))
    assert later["age_s"] == result["age_s"] + 200
    assert later["transport"] == result["transport"]
    direct = B.fetch_public_receipt(now=NOW, opener=opener, token="test-token", raw_receipt=True)
    assert direct["spark_live_step_at"] == her54()["spark_live_step_at"]
    assert direct["transport"] == result["transport"]


def test_corrupt_immutable_blob_fails_closed_instead_of_raw_fallback():
    import base64
    import io
    raw = json.dumps(her54(at="2026-12-19T18:00:00Z")).encode()
    def opener(req, timeout):
        if req.full_url.endswith("/git/ref/heads/main"):
            return io.BytesIO(json.dumps({"object": {"sha": "a"*40, "type": "commit"}}).encode())
        if "api.github.com" in req.full_url:
            return io.BytesIO(json.dumps({"type": "file", "encoding": "base64",
                "size": len(raw), "sha": "b"*40, "content": base64.b64encode(raw).decode()}).encode())
        raise AssertionError("corrupt immutable bytes must not trigger raw fallback")
    assert B.fetch_public_receipt(now=NOW, opener=opener, token="test-token") is None


def test_transport_failure_can_only_fall_back_to_honestly_old_branch():
    import io
    raw = json.dumps(her54(at="2026-12-19T18:00:00Z")).encode()
    def opener(req, timeout):
        if "api.github.com" in req.full_url:
            raise OSError("transient transport failure")
        assert "Authorization" not in req.headers
        return io.BytesIO(raw)
    result = B.fetch_public_receipt(now=NOW, opener=opener, token="test-token")
    assert result["transport"]["method"] == "raw_branch_fallback_unpinned"
    assert result["transport"]["source_commit"] is None
    assert result["stale"] is True
    assert result["live_step"] == her54()["spark_live_step"]


def test_future_and_invalid_runner_clocks_never_become_fresh():
    future = her54(at="2026-12-19T20:16:00Z")
    assert B.spark_receipt_from_her54(future, now=NOW) is None
    assert B.spark_receipt_from_her54({**her54(), "generated_at_utc": "2026-12-19T20:00:00Z"}, now=NOW) is None
    assert B.spark_receipt_from_her54(her54(at="2026-12-19T20:09:21"), now=NOW) is None
