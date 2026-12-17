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
            rows = (root / "onyxx-cycles.jsonl").read_text().splitlines()
            self.assertEqual(len(rows), 1)
            entry = json.loads(rows[0])
            self.assertEqual(entry["tick"], 1)
            self.assertEqual(entry["onyxx_ledger"]["prev_hash"], "genesis")
            self.assertEqual(entry["onyxx_ledger"]["format"], "zeref-onyxx-ledger-link/v1")
            self.assertEqual(json.loads((root / "onyxx-latest.json").read_text())["tick"], 1)

    def test_appends_monotonic_cycles_with_hash_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = publisher.append_cycle(root, cycle(1, 1))
            second = publisher.append_cycle(root, cycle(2, 2))
            rows = [json.loads(x) for x in (root / "onyxx-cycles.jsonl").read_text().splitlines()]
            self.assertEqual(second["status"], "appended")
            self.assertEqual(rows[1]["onyxx_ledger"]["prev_hash"], first["record_hash"])
            self.assertEqual(rows[1]["tick"], 2)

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
            publisher.append_cycle(root, cycle())
            result = publisher.append_cycle(root, cycle())
            self.assertEqual(result["status"], "already_appended")
            self.assertEqual(len((root / "onyxx-cycles.jsonl").read_text().splitlines()), 1)


    def test_preserves_existing_legacy_raw_cycle_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = cycle(33, 32)
            (root / "onyxx-cycles.jsonl").write_text(json.dumps(legacy) + "\\n")
            result = publisher.append_cycle(root, cycle(34, 33))
            rows = [json.loads(x) for x in (root / "onyxx-cycles.jsonl").read_text().splitlines()]
            self.assertEqual(result["status"], "appended")
            self.assertEqual(len(rows), 2)
            self.assertNotIn("onyxx_ledger", rows[0])
            self.assertEqual(rows[1]["onyxx_ledger"]["prev_hash"], publisher.digest(legacy))

    def test_rejects_unverified_or_bad_hash_chain(self):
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
