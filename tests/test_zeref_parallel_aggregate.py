"""Fail-closed parallel aggregation for the Zeref 006 round.

The matrix legs replace sequential steps only. Selection must stay the
pairwise challenger fold in index order, candidate 3 must stay skipped,
and a missing or invalid leg must leave nothing selectable behind.
"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location(
    "zeref_parallel_aggregate", ROOT / "scripts" / "zeref_parallel_aggregate.py")
agg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agg)

PARENT = "a" * 64
BARS = {"chat_a": 3.40, "retention": 4.60}


def rec(index, score, dose):
    return {"index": index, "chat_a_nll": score, "retention_nll": 4.50,
            "selection_score": score, "selection_bars": dict(BARS),
            "effective_dose": dose, "kept_step": 320, "ema_decay": 0.98,
            "best_in_cycle": {"best_in_cycle_step": 320}, "recipe": {"index": index}}


class ParallelAggregateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.legs = base / "legs"
        self.root = base / "build" / "zeref-006"
        (self.root / "inputs").mkdir(parents=True)
        (base / "build" / "public-14k").mkdir(parents=True)
        (base / "build" / "public-14k" / "model.safetensors").write_bytes(b"ref")
        for rel in ("chat-mix.jsonl", "inputs/native-evidence-manifest.json",
                    "train-env.sh", "run-phase.sh", "spark-ticks.jsonl"):
            (self.root / rel).write_text("x")
        self.parent = base / "parent"
        self.parent.mkdir()
        (self.parent / "metadata.json").write_text("{}")
        self.make_control()
        # Candidate 1 is worse by less than the dose tolerance but has
        # the higher effective dose and both are gate-clean, so the
        # pairwise rule picks candidate 1 over the strict minimum.
        self.make_candidate(0, rec(0, 3.300, 10.0))
        self.make_candidate(1, rec(1, 3.304, 20.0))
        self.make_candidate(2, rec(2, 3.320, 30.0))
        self.make_skipped(3)

    def tearDown(self):
        self.tmp.cleanup()

    def leg(self, variant):
        d = self.legs / variant
        (d / "cycle").mkdir(parents=True, exist_ok=True)
        (d / "trainer.log").write_text(variant + "\n")
        return d

    def make_control(self):
        d = self.leg("control")
        (d / "cycle" / "control.json").write_text(json.dumps(
            {"control": {"chat_nll": 3.5}, "parent_checkpoint_sha256": PARENT}))
        (d / "cycle" / "clock.json").write_text(json.dumps(
            {"candidates_t0_unix": 1, "source": "control step finished"}))
        self.make_recovery(d, None, 0)

    def make_candidate(self, index, record, parent=PARENT):
        d = self.leg("candidate-%d" % index)
        (d / "cycle" / ("candidate-%d.json" % index)).write_text(json.dumps(
            {"rec": record, "parent_checkpoint_sha256": parent}))
        (d / "cycle" / "best.json").write_text(json.dumps(
            {"index": index, "parent_checkpoint_sha256": parent}))
        (d / "cycle" / "best-state.pt").write_bytes(b"state-%d" % index)
        self.make_recovery(d, index, 320)

    def make_skipped(self, index):
        d = self.leg("candidate-%d" % index)
        (d / "cycle" / ("candidate-%d.json" % index)).write_text(json.dumps(
            {"skipped": {"index": index, "reason": "job clock"}}))

    def make_recovery(self, leg_dir, candidate, attempted):
        label = "baseline" if candidate is None else "candidate-%d" % candidate
        rel = "recovery/%s-%06d" % (label, attempted)
        (leg_dir / rel).mkdir(parents=True, exist_ok=True)
        (leg_dir / "recovery-progress.json").write_text(json.dumps(
            {"checkpoint": rel, "candidate": candidate,
             "attempted_updates": attempted, "applied_optimizer_steps": attempted,
             "parent_checkpoint_sha256": PARENT}))

    def run_agg(self):
        return agg.main(["--legs", str(self.legs), "--root", str(self.root),
                         "--parent-path", str(self.parent)])

    def test_fold_winner_and_state_and_log_order(self):
        self.assertEqual(self.run_agg(), 0)
        best = json.loads((self.root / "cycle" / "best.json").read_text())
        self.assertEqual(best["index"], 1)
        self.assertEqual((self.root / "cycle" / "best-state.pt").read_bytes(), b"state-1")
        self.assertEqual((self.root / "trainer.log").read_text(),
                         "control\ncandidate-0\ncandidate-1\ncandidate-2\ncandidate-3\n")
        progress = json.loads((self.root / "recovery-progress.json").read_text())
        self.assertEqual(progress["candidate"], 2)

    def test_missing_leg_fails_closed_with_no_selectable_state(self):
        (self.root / "cycle").mkdir(exist_ok=True)
        (self.root / "cycle" / "best.json").write_text("{}")
        (self.root / "cycle" / "best-state.pt").write_bytes(b"stale")
        import shutil
        shutil.rmtree(self.legs / "candidate-2")
        self.assertEqual(self.run_agg(), 1)
        self.assertFalse((self.root / "cycle" / "best.json").exists())
        self.assertFalse((self.root / "cycle" / "best-state.pt").exists())

    def test_candidate_3_trained_fails_closed(self):
        self.make_candidate(3, rec(3, 3.200, 40.0))
        self.assertEqual(self.run_agg(), 1)
        self.assertFalse((self.root / "cycle" / "best.json").exists())

    def test_parent_mismatch_fails_closed(self):
        self.make_candidate(2, rec(2, 3.320, 30.0), parent="b" * 64)
        self.assertEqual(self.run_agg(), 1)
        self.assertFalse((self.root / "cycle" / "best.json").exists())

    def test_failed_candidate_recovery_is_furthest_partial(self):
        import shutil
        shutil.rmtree(self.legs / "candidate-1" / "cycle")
        d = self.legs / "candidate-1"
        (d / "cycle").mkdir()
        self.make_recovery(d, 1, 224)
        self.assertEqual(self.run_agg(), 1)
        progress = json.loads((self.root / "recovery-progress.json").read_text())
        self.assertEqual(progress["candidate"], 1)
        self.assertEqual(progress["attempted_updates"], 224)

    def test_growth_wip_highest_index_wins(self):
        for index in (0, 2):
            wip = self.legs / ("candidate-%d" % index) / "growth"
            wip.mkdir()
            (wip / "growth-wip-new.pt").write_bytes(b"wip-%d" % index)
        self.assertEqual(self.run_agg(), 0)
        self.assertEqual((self.root / "growth" / "growth-wip-new.pt").read_bytes(), b"wip-2")


if __name__ == "__main__":
    unittest.main()
