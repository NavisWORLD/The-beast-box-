import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_onyxx_publish as publisher


def cycle(tick=1, chain_seq=1, chain_head=None):
    return {
        "schema": "zeref-onyxx-layer-cycle/v1",
        "tick": tick,
        "chain_seq": chain_seq,
        "chain_head": chain_head or ("%064x" % chain_seq),
        "chain_verified": True,
        "mode": "heartbeat",
    }


class OnyxxPublisherTests(unittest.TestCase):
    def test_appends_ledger_and_latest_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = publisher.append_cycle(root, cycle())
            self.assertEqual(result["status"], "appended")
            entry = json.loads((root / "onyxx-cycles.jsonl").read_text().splitlines()[0])
            self.assertEqual(entry["onyxx_ledger"]["prev_hash"], "genesis")
            self.assertEqual(entry["onyxx_ledger"]["record_hash"], result["record_hash"])
            self.assertEqual(json.loads((root / "onyxx-latest.json").read_text())["tick"], 1)

    def test_appends_monotonic_cycles_with_hash_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = publisher.append_cycle(root, cycle(1, 1))
            second = publisher.append_cycle(root, cycle(2, 2))
            rows = [json.loads(x) for x in (root / "onyxx-cycles.jsonl").read_text().splitlines()]
            self.assertEqual(rows[1]["onyxx_ledger"]["prev_hash"], first["record_hash"])
            self.assertEqual(second["prev_hash"], first["record_hash"])

    def test_rejects_non_monotonic_tick_and_chain_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            publisher.append_cycle(root, cycle(2, 2))
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, cycle(2, 3))
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, cycle(3, 2))

    def test_idempotent_retry_does_not_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = publisher.append_cycle(root, cycle())
            retry = publisher.append_cycle(root, cycle())
            self.assertEqual(retry["status"], "already_appended")
            self.assertEqual(retry["record_hash"], first["record_hash"])
            self.assertEqual(len((root / "onyxx-cycles.jsonl").read_text().splitlines()), 1)

    def test_preserves_existing_legacy_raw_cycle_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = cycle(33, 32)
            (root / "onyxx-cycles.jsonl").write_text(json.dumps(legacy) + "\n")
            result = publisher.append_cycle(root, cycle(34, 33))
            rows = [json.loads(x) for x in (root / "onyxx-cycles.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["onyxx_ledger"]["prev_hash"], publisher.digest(legacy))
            self.assertEqual(result["prev_hash"], publisher.digest(legacy))

    def test_rejects_unverified_or_tampered_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = cycle()
            bad["chain_verified"] = False
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, bad)
            publisher.append_cycle(root, cycle())
            path = root / "onyxx-cycles.jsonl"
            entry = json.loads(path.read_text())
            entry["tick"] = 9
            path.write_text(json.dumps(entry) + "\n")
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, cycle(2, 2))


if __name__ == "__main__":
    unittest.main()


class OnyxxLedgerRotationTests(unittest.TestCase):
    def test_rotation_archives_segment_and_chain_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tick in range(1, 6):
                publisher.append_cycle(root, cycle(tick, tick), rotate_bytes=1)
            manifest = json.loads((root / "onyxx-ledger-manifest.json").read_text())
            self.assertEqual(manifest["schema"], "zeref-onyxx-ledger-manifest/v1")
            self.assertIsNone(manifest["lifetime_ceiling"])
            self.assertEqual(manifest["total_records"], 5)
            self.assertGreaterEqual(manifest["segment_count"], 3)
            self.assertEqual(manifest["last_tick"], 5)
            total = manifest["active_records"] + sum(
                s["records"] for s in manifest["segments"])
            self.assertEqual(total, 5)
            for segment in manifest["segments"]:
                data = (root / segment["file"]).read_bytes()
                self.assertEqual(len(data), segment["bytes"])
            # Next append still verifies segment hashes and the chain.
            result = publisher.append_cycle(root, cycle(6, 6), rotate_bytes=1)
            self.assertEqual(result["total_records"], 6)
            active = [json.loads(x) for x in
                      (root / "onyxx-cycles.jsonl").read_text().splitlines() if x.strip()]
            self.assertEqual(active[-1]["tick"], 6)

    def test_tampered_segment_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tick in range(1, 4):
                publisher.append_cycle(root, cycle(tick, tick), rotate_bytes=1)
            manifest = json.loads((root / "onyxx-ledger-manifest.json").read_text())
            segment = root / manifest["segments"][0]["file"]
            segment.write_bytes(segment.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, cycle(4, 4), rotate_bytes=1)

    def test_manifest_counters_grow_without_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = publisher.append_cycle(root, cycle(1, 1))
            second = publisher.append_cycle(root, cycle(2, 2))
            self.assertEqual(first["total_records"], 1)
            self.assertEqual(second["total_records"], 2)
            self.assertGreater(second["total_bytes"], first["total_bytes"])
            self.assertEqual(second["segment_count"], 0)
            self.assertIsNone(second["rotated_segment"])


class OnyxxExactlyOnceTests(unittest.TestCase):
    def test_retry_with_different_content_is_a_fork(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            publisher.append_cycle(root, cycle(1, 1))
            fork = cycle(1, 1)
            fork["mode"] = "study"
            with self.assertRaises(ValueError):
                publisher.append_cycle(root, fork)
            latest = json.loads((root / "onyxx-latest.json").read_text())
            self.assertEqual(latest["mode"], "heartbeat")

    def test_retry_of_archived_tail_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            publisher.append_cycle(root, cycle(1, 1))
            publisher.append_cycle(root, cycle(2, 2), rotate_bytes=1)
            # Active file lost after rotation archived tick 1 and the
            # manifest tail is tick 1: retrying tick 1 must not raise
            # non-monotonic and must not append a duplicate.
            (root / "onyxx-cycles.jsonl").unlink()
            retry = publisher.append_cycle(root, cycle(1, 1),
                                           rotate_bytes=1)
            self.assertEqual(retry["status"], "already_appended")
            self.assertFalse((root / "onyxx-cycles.jsonl").exists())
