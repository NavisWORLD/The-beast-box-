import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from zeref_public_recollection import build

CHECKPOINT = "3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
FIXTURE = Path(os.environ.get("PUBLIC_RECOLLECTION_FIXTURE",
    ROOT / "evidence" / "zeref-recollection-pins" / (CHECKPOINT + ".json")))


class PublicRecollectionTests(unittest.TestCase):
    def setUp(self):
        self.wrapper = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.raw = self.wrapper["raw_receipt_json"].encode("utf-8")
        self.d = json.loads(self.raw)
        self.kw = dict(pin=59504,checkpoint=CHECKPOINT,run="52603492395",
                       attempt="1",artifact="18185689048",
                       artifact_sha="4e2e4fc0cdef10ba6b6797466ae04aaa4f72c272faa7c163c439a0d68c312837",
                       generated_at="2026-12-29T21:37:13Z")

    def test_exact_current_round(self):
        self.assertEqual(build(self.raw, **self.kw), self.wrapper)
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(),
                         "2fb822ccac5eda7db625c36db8a031b18b2119cbe09fa2fca564b24cc0f630de")
        for arm in ("taught", "control"):
            self.assertEqual(self.d["summary"]["candidate"][arm]["all"],
                             {"hits":0,"planned":15,"scored":15,"rate":0})

    def test_actual_public_receipt_reconnects_only_taught_source_identities(self):
        from zeref_lesson_dose import recall_feedback
        result = recall_feedback(FIXTURE, {"training_steps":59504,"checkpoint_sha256":CHECKPOINT})
        self.assertEqual(result["status"],"verified")
        self.assertEqual(set(result["targets"]),{x["source_row_sha256"] for x in self.d["plan"]["taught"]})
        self.assertFalse(set(result["targets"]) & {x["source_row_sha256"] for x in self.d["plan"]["control"]})
        self.assertNotIn("raw_receipt_json",result)

    def test_reject_wrong_pin_or_source(self):
        for patch in ({"pin":56304},{"checkpoint":"0"*64},{"run":"52603492396"},
                      {"attempt":"2"},{"artifact_sha":"bad"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                build(self.raw, **{**self.kw, **patch})

    def assert_invalid(self, mutate):
        d=json.loads(self.raw)
        mutate(d)
        with self.assertRaises(ValueError):
            build(json.dumps(d).encode(), **self.kw)

    def test_reject_unmeasured_partial_and_unexposed(self):
        for patch in ({"status":"partial"},{"teacher":"on"},{"retrieval":"on"},
                      {"exposure_status":"per_row_exposure_unmeasured"}):
            self.assert_invalid(lambda d:d.update(patch))
        self.assert_invalid(lambda d:d["plan"]["taught"][0].update(kept_applied_draws=0))
        self.assert_invalid(lambda d:d["plan"]["control"][0].update(origin="https://private.example/foo"))

    def test_reject_fabricated_hits_denominators_and_dropped_rows(self):
        self.assert_invalid(lambda d:d["summary"]["candidate"]["taught"]["all"].update(hits=1))
        self.assert_invalid(lambda d:d["summary"]["candidate"]["control"]["all"].update(scored=14))
        self.assert_invalid(lambda d:d["verbatim"]["candidate"]["taught"].pop())
        self.assert_invalid(lambda d:d["verbatim"]["candidate"]["taught"][0].update(hit=True))
        self.assert_invalid(lambda d:d["verbatim"]["candidate"]["taught"][0].update(prompt="changed"))
        self.assert_invalid(lambda d:d["differences"]["all"].update(candidate_taught_minus_control=0.5))


if __name__ == "__main__":
    unittest.main()
