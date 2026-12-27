import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_self_study_join import canonical, digest, join, normalize, validate_corrective_copy
from zeref_self_study import _hash16


def parent(topic="caterpillar"):
    a = f"The {topic} is the larva of a butterfly or moth."
    q = f"What does {topic} mean?"
    copy = {"user": f"Remember this word: {topic}. What word did I say?",
            "assistant": topic + ".", "label": "CORRECTIVE_COPY"}
    return {"user": q, "assistant": a, "mode": "chat", "label": "TAUGHT",
            "license": "CC-BY-SA-4.0", "origin": "https://en.wiktionary.org/wiki/" + topic,
            "source": "zeref-self-study-taught", "narrator": "teacher-recovery",
            "speaker_label": "TEACHER_NOT_BEAST_VOICE",
            "narration_provenance": {"narrator": "teacher-recovery",
                "speaker_label": "TEACHER_NOT_BEAST_VOICE", "teacher_model": "smollm2:360m",
                "teacher_reply": a, "teacher_review": "PASS", "teacher_review_passed": True,
                "source_excerpt": f"The word {topic} means the larva of a butterfly or moth.",
                "narration_attempts": [{"reply": "It's a flower."}],
                "recovery": {"candidate": a, "candidate_admitted": True,
                    "candidate_sha256": digest(a.encode()), "speaker_label": "TEACHER_NOT_BEAST_VOICE",
                    "corrective_copy_examples": [copy, {"user": q, "assistant": a, "label": "TAUGHT"}]}}}


class TestStudyJoin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.mix, self.source, self.main, self.oracle, self.gate = [root / n for n in ("mix", "source", "main", "oracle", "gate")]
        self.mix.write_bytes(b""); self.main.write_bytes(b"")
        self.source.write_bytes(canonical(parent()) + b"\n")
        self.set_oracle("not a real question")
        self.gate.write_text(json.dumps({"items": 1, "rows": [{"p": _hash16("other gate"), "a": None, "pb": []}]}))

    def set_oracle(self, text):
        self.oracle.write_text(json.dumps({"format": "zeref-self-study-heldout-hashes-v1",
            "oracle_unique_normalized": 1, "hashes": [digest(normalize(text).encode())]}))

    def run_join(self):
        raw = self.source.read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        return join(self.mix, self.source, self.main, self.oracle, self.gate, "a"*40, blob)

    def test_distinct_copy_and_parent_once(self):
        body, receipt = self.run_join()
        out = [json.loads(x) for x in body.splitlines()]
        self.assertEqual([r["label"] for r in out], ["TAUGHT", "CORRECTIVE_COPY"])
        self.assertEqual(out[1]["assistant"], "caterpillar.")
        self.assertEqual(out[1]["study_parent_sha256"], digest(canonical(parent())))
        self.assertEqual(receipt["rows"][1]["parent_sha256"], receipt["rows"][0]["source_row_sha256"])
        self.assertEqual(receipt["rows"][1]["mix_row_sha256"], digest(canonical(out[1])))
        self.assertEqual([r["pool_repeats"] for r in receipt["rows"]], [1, 1])
        self.assertEqual([r["weight_at_recipe_20"] for r in receipt["rows"]], [20, 20])
        self.mix.write_bytes(body)
        body2, receipt2 = self.run_join()
        self.assertEqual(body2, body)
        self.assertEqual(receipt2["counts"], {"already_in_mix": 2})

    def test_normalized_heldout_blocks_parent_and_copy(self):
        self.set_oracle(" WHAT DOES CATERPILLAR MEAN!!!")
        body, receipt = self.run_join()
        self.assertEqual(body, b"")
        self.assertEqual(receipt["counts"], {"heldout_oracle": 1})

    def test_gate_copy_screen(self):
        example = parent()["narration_provenance"]["recovery"]["corrective_copy_examples"][0]
        from zeref_self_study import norm
        self.gate.write_text(json.dumps({"items": 1, "rows": [{"p": _hash16(norm(example["user"])), "a": None, "pb": []}]}))
        body, receipt = self.run_join()
        self.assertEqual(len(body.splitlines()), 1)
        self.assertEqual(receipt["counts"]["heldout_exact"], 1)

    def test_main_dedup_even_when_not_sampled_in_mix(self):
        self.main.write_bytes(canonical(parent()) + b"\n")
        body, receipt = self.run_join()
        self.assertEqual(body, b"")
        self.assertEqual(receipt["counts"], {"already_on_main_not_in_mix": 1})

    def test_missing_oracle_or_wrong_blob_fail_closed(self):
        self.oracle.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_join()
        with self.assertRaises(ValueError):
            join(self.mix, self.source, self.main, self.oracle, self.gate, "a"*40, "b"*40)
        self.assertEqual(self.mix.read_bytes(), b"")

    def test_copy_requires_correct_parent_and_exact_topic(self):
        row = parent()
        valid = row["narration_provenance"]["recovery"]["corrective_copy_examples"][0]
        self.assertTrue(validate_corrective_copy(valid, row))
        self.assertFalse(validate_corrective_copy(dict(valid, assistant="wrong."), row))
        self.assertFalse(validate_corrective_copy(valid, dict(row, speaker_label="Zeref")))

    def test_duplicate_source_prompt(self):
        self.source.write_bytes((canonical(parent()) + b"\n") * 2)
        body, receipt = self.run_join()
        self.assertEqual(len(body.splitlines()), 2)
        self.assertEqual(receipt["counts"]["duplicate_source_prompt"], 1)


if __name__ == "__main__":
    unittest.main()
