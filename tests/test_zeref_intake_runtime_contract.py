"""Regression contracts for run 815 and Talk landing run 704."""
import subprocess
import sys
from pathlib import Path

import tempfile
import unittest

from scripts.zeref_educational_screen import (
    _digest_hashes, prompt_hash, screen_mix_rows, verify_mix_rows,
)

ROOT = Path(__file__).resolve().parents[1]


class IntakeRuntimeContract(unittest.TestCase):
    def test_initial_intake_quarantines_unhashable_candidates_but_final_stays_strict(self):
        blocked = prompt_hash("held out question")
        oracle = {"hashes": frozenset([blocked]), "oracle_hash_count": 1,
                  "oracle_sha256": _digest_hashes([blocked]),
                  "oracle_source_sha256": "a" * 64, "oracle_file_sha256": "b" * 64}
        opts = dict(oracle=oracle, gate_prompts=["protected gate question"])
        good = {"user": "safe lesson", "assistant": "safe answer", "source": "safe"}
        punct = {"user": "?!", "assistant": "answer", "source": "punct"}
        nested = {"user": "valid text", "messages": [{"role": "user", "content": "..."}], "source": "nested"}
        held = {"user": "held out question", "assistant": "answer", "source": "held"}
        gate = {"user": "protected gate question", "assistant": "answer", "source": "gate"}
        rows = [good, punct, nested, held, gate]
        kept, receipt = screen_mix_rows(rows, **opts, exclude_unhashable_candidates=True)
        assert kept == [good] and rows == [good, punct, nested, held, gate]
        assert receipt["input_rows"] == 5 and receipt["excluded_rows"] == 4
        assert receipt["invalid_rows"] == 2
        assert receipt["invalid_excluded_by_source"] == {"nested": 1, "punct": 1}
        assert receipt["oracle_collision_rows"] == receipt["gate_collision_rows"] == 1
        assert verify_mix_rows(kept, **opts)["invalid_rows"] == 0
        for bad in (punct, nested, held, gate):
            with self.assertRaises(ValueError):
                verify_mix_rows([good, bad], **opts)
    

    def test_talk_landing_validator_imports_in_isolated_data_branch(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp_path = Path(folder)
            flow = (ROOT / ".github/workflows/zeref-talk-lessons-land.yml").read_text()
            for name in ("zeref_talk_teacher.py", "zeref_recorded_talk_condition.py"):
                assert f'git show "$MAIN_SHA:scripts/{name}"' in flow
                (tmp_path / name).write_bytes((ROOT / "scripts" / name).read_bytes())
            subprocess.run([sys.executable, "-I", "-c",
                            "import sys;sys.path.insert(0,sys.argv[1]);from zeref_talk_teacher import validate_talk_lesson_row",
                            str(tmp_path)], cwd=tmp_path, check=True)
    

if __name__ == '__main__':
    unittest.main()
