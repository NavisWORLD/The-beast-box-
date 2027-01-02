import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_educational_screen as S


def test_empty_prompt_row_is_excluded_with_receipt_not_crash():
    oracle = {"hashes": frozenset({"a" * 64}), "oracle_hash_count": 1,
              "oracle_sha256": S._digest_hashes({"a" * 64}),
              "oracle_source_sha256": "b" * 64, "oracle_file_sha256": "c" * 64}
    kept, receipt = S.screen_mix_rows(
        [{"user": "?!?", "assistant": "x", "source": "fixture"},
         {"user": "What is the fictional fixture marker ZQ184?", "assistant": "y", "source": "fixture"}],
        oracle=oracle, gate_prompts=["unrelated gate prompt"],
        exclude_unhashable_candidates=True)
    assert [row["user"] for row in kept] == ["What is the fictional fixture marker ZQ184?"]
    assert receipt["invalid_rows"] == 1
    assert receipt["excluded_rows"] == 1
    assert receipt["invalid_excluded_by_source"] == {"fixture": 1}
