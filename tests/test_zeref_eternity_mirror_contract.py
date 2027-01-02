import pathlib
import unittest

SCRIPT = (
    pathlib.Path(__file__).resolve().parents[1]
    / "apps/beastbox-cloud/scripts/zeref-eternity-mirror.mjs"
)


class EternityMirrorContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCRIPT.read_text(encoding="utf-8")

    def test_transient_storage_failures_are_retried(self):
        self.assertIn("TimeoutError", self.text)
        self.assertIn("retryTransient", self.text)
        self.assertIn("408,429,500,502,503,504", self.text)

    def test_event_verification_is_bounded_concurrency(self):
        self.assertIn("MIRROR_CONCURRENCY=12", self.text)
        self.assertIn("Promise.all", self.text)

    def test_append_only_create_only_semantics_unchanged(self):
        self.assertIn("ifNoneMatch:'*'", self.text)
        self.assertIn("Existing immutable event differs", self.text)
        self.assertNotIn("deleteBlob", self.text)
        self.assertIn("deletes:0", self.text)


if __name__ == "__main__":
    unittest.main()
