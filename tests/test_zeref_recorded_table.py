import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from scripts import zeref_recorded_table as table


class RecordedTransport(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "table"
        self.sleep = Mock()
        self.open = Mock()
        self.good = Mock(status=200)
        self.good.geturl.return_value = table.ROOT + "quantum-dice-table.bin"
        self.good.read.return_value = b"x" * table.dice.TABLE_BYTES
        self.good.__enter__ = Mock(return_value=self.good)
        self.good.__exit__ = Mock(return_value=False)

    def fetch(self, **kw):
        return table.fetch(self.target, opener=self.open, sleep=self.sleep, **kw)

    def test_transient_then_verified_recovery(self):
        digest = hashlib.sha256(self.good.read.return_value).hexdigest()
        meta = table.verify_origin(table.PROOF.read_bytes())
        self.open.side_effect = [HTTPError("", 503, "", {}, None), URLError(TimeoutError()), self.good]
        with patch.object(table.dice, "TABLE_SHA256", digest), patch.object(
                table, "verify_origin", return_value=meta):
            result = self.fetch()
        self.assertEqual(result["attempts"], 3)
        self.assertEqual(result["label"], "RECORDED")
        self.assertEqual(self.target.read_bytes(), self.good.read.return_value)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [1, 2])

    def test_exhausted(self):
        self.open.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.fetch()
        self.assertEqual(self.open.call_count, 4)
        self.assertFalse(self.target.exists())

    def test_permanent(self):
        self.open.side_effect = HTTPError("", 404, "", {}, None)
        with self.assertRaises(HTTPError):
            self.fetch()
        self.sleep.assert_not_called()

    def test_wrong_size_hash_and_lineage(self):
        self.open.return_value = self.good
        self.target.write_bytes(b"keep")
        for raw in (b"", self.good.read.return_value, self.good.read.return_value + b"x"):
            self.good.read.return_value = raw
            with self.assertRaises(ValueError):
                self.fetch()
        self.good.geturl.return_value = "wrong"
        with self.assertRaisesRegex(ValueError, "source"):
            self.fetch()
        self.assertEqual(self.target.read_bytes(), b"keep")
        self.sleep.assert_not_called()

    def test_missing_or_changed_provenance(self):
        with self.assertRaises(FileNotFoundError):
            self.fetch(proof=self.target)
        self.target.write_bytes(table.PROOF.read_bytes().replace(b"QC67", b"QC68"))
        with self.assertRaises(ValueError):
            self.fetch(proof=self.target)
        self.open.assert_not_called()
