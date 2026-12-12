from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from beastbox.quantum_providers.experimental_memory import (
    append_experimental_turn,
    retrieve_experimental_turns,
)


class ZerefExperimentalMemoryTests(unittest.TestCase):
    def test_append_only_chain_and_future_retrieval_by_words_and_c54_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / "zeref_exp_ledger_v1.jsonl"
            state_a = "a" * 64
            state_b = "b" * 64
            first = append_experimental_turn(
                ledger,
                prompt="Describe the ocean.",
                primary_reply="The ocean has tides.",
                observer_reflection="The reply mentions moving water.",
                c54_hash=state_a,
            )
            second = append_experimental_turn(
                ledger,
                prompt="What makes stars shine?",
                primary_reply="Stars emit light through fusion.",
                observer_reflection="The observer connects light and energy.",
                c54_hash=state_b,
            )
            rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["prev_hash"], first["entry_hash"])
            self.assertEqual(second["prev_hash"], first["entry_hash"])
            result = retrieve_experimental_turns(ledger, query="energy light", c54_hash=state_b)
            self.assertEqual(result["ledger_entries_verified"], 2)
            self.assertEqual(result["matches"][0]["entry_hash"], second["entry_hash"])
            self.assertEqual(result["canonical_untouched"], "bb-deada969")
            self.assertFalse(result["canonical_memory_read"])
            self.assertFalse(result["canonical_memory_write"])

    def test_tampered_entry_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / "zeref_exp_ledger_v1.jsonl"
            append_experimental_turn(
                ledger,
                prompt="Remember the moon.",
                primary_reply="The moon reflects sunlight.",
                observer_reflection="The answer is about reflected light.",
                c54_hash="c" * 64,
            )
            row = json.loads(ledger.read_text(encoding="utf-8"))
            row["primary_reply"] = "fabricated"
            ledger.write_text(json.dumps(row) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "entry hash mismatch"):
                retrieve_experimental_turns(ledger, query="moon")

    def test_canonical_store_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "zeref_session_context_v1"
            with self.assertRaisesRegex(ValueError, "canonical session store"):
                append_experimental_turn(
                    path,
                    prompt="test",
                    primary_reply="test",
                    observer_reflection="test",
                    c54_hash="d" * 64,
                )


if __name__ == "__main__":
    unittest.main()
