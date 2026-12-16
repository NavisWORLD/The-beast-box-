"""Contract tests for the separately held-out Zeref prime-number lesson pack."""
import json
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TRAIN=ROOT/"evidence/zeref-lessons-007/dialogue.jsonl"
HELD=ROOT/"evidence/zeref-lessons-007/heldout.jsonl"
CORPUS=ROOT/"scripts/zeref_chat_corpus.py"
def divisors(n): return [d for d in range(1,n+1) if n%d==0]
class PrimeLessonPack(unittest.TestCase):
 def test_training_pairs_are_unique_and_correct(self):
  rows=[json.loads(x) for x in TRAIN.read_text().splitlines() if x.strip()]
  self.assertGreaterEqual(len(rows),10)
  self.assertEqual(len({r["user"].casefold() for r in rows}),len(rows))
  self.assertTrue(all(r["source"]=="zeref-lessons-007" for r in rows))
  self.assertTrue(any("exactly two positive divisors" in r["assistant"] for r in rows))
  self.assertTrue(any("1, 3, and 9" in r["assistant"] for r in rows))
  self.assertTrue(any("no remainder" in r["assistant"] for r in rows))
 def test_unseen_transfer_prompts_are_not_training_rows(self):
  train=[json.loads(x) for x in TRAIN.read_text().splitlines() if x.strip()]
  held=[json.loads(x) for x in HELD.read_text().splitlines() if x.strip()]
  train_prompts={r["user"].casefold() for r in train}
  self.assertTrue(held)
  for row in held:
   self.assertNotIn(row["user"].casefold(),train_prompts)
   n=int(row["user"].split()[1])
   self.assertEqual(divisors(n),row["expected_divisors"])
   self.assertEqual(len(divisors(n))==2,row["expected_prime"])
 def test_training_mix_includes_only_the_training_file_at_a_bounded_share(self):
  src=CORPUS.read_text()
  self.assertIn('("evidence/zeref-lessons-007/dialogue.jsonl",0.05,1)',src)
  self.assertNotIn('evidence/zeref-lessons-007/heldout.jsonl',src)
if __name__=="__main__": unittest.main()
