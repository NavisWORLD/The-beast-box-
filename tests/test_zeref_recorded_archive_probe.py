import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import zeref_recorded_archive_probe as q


class ArchiveProbeContract(unittest.TestCase):
    def test_chunk_hash_and_full_tail(self):
        chunk = bytes(range(256)) * (q.CHUNK // 256) + bytes(8)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'table'
            path.write_bytes(chunk)
            with patch.object(q.dice, 'TABLE_BYTES', len(chunk)), patch.object(
                    q.dice, 'TABLE_SHA256', hashlib.sha256(chunk).hexdigest()):
                self.assertEqual(b''.join(q.chunks(path)), chunk)
                self.assertEqual([len(x) for x in q.chunks(path)], [q.CHUNK, 8])
                path.write_bytes(chunk[:-1] + b'\x01')
                with self.assertRaises(ValueError):
                    list(q.chunks(path))
                path.write_bytes(chunk[:-1])
                with self.assertRaises(ValueError):
                    list(q.chunks(path))
                path.write_bytes(chunk + b'\x00')
                with self.assertRaises(ValueError):
                    list(q.chunks(path))

    def test_matched_controls(self):
        chunk = bytes([0, 255, 128, 64, 32, 16, 8, 4]) * 12
        correct = q.pre_rows(chunk, 'correct')
        shuffled = q.pre_rows(chunk, 'shuffled')
        zero = q.pre_rows(chunk, 'zero')
        self.assertEqual(len(correct), 8)
        self.assertTrue(all(len(v) == 36 for v in correct))
        self.assertTrue(all(v[:24] == [0.0]*24 for v in correct))
        self.assertTrue(all(-1 <= x <= 1 for v in correct for x in v))
        self.assertEqual(sorted(correct), sorted(shuffled))
        self.assertEqual(shuffled, correct[1:]+correct[:1])
        self.assertEqual(zero, [[0.0]*36]*8)
        self.assertEqual(q.lane_rows(b'\xff'*8)[0], [1.0]*8+[0.0]*4)
        with self.assertRaises(ValueError):
            q.lane_rows(b'\x00'*9)
        with self.assertRaises(ValueError):
            q.pre_rows(chunk, 'wrong')


if __name__ == '__main__':
    unittest.main()
