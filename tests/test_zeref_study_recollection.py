import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_study_recollection as R


def taught(topic="caterpillar"):
    return {"user": f"What does {topic} mean?", "assistant":
            f"The {topic} is the larva of a butterfly or moth.",
            "label": "TAUGHT", "source": "zeref-self-study-taught", "mode": "chat",
            "license": "CC-BY-SA-4.0", "origin": f"https://en.wiktionary.org/wiki/{topic}"}


def control(topic="dragonfly"):
    return {"word": topic, "definition": "A flying insect with long slender wings.",
            "source": "wiktionary", "source_url": f"https://en.wiktionary.org/wiki/{topic}",
            "license": "CC-BY-SA-4.0"}


def join(row):
    return {"schema": "zeref-006-self-study-join/v1", "status": "screened",
            "source_commit": "a"*40, "rows": [{"kind": "TAUGHT", "status": "added",
              "source_row_sha256": "b"*64, "mix_row_sha256": R.row_sha(row)}]}


def screen(*topics):
    return {R.prompt_hash(R.prompts(topic)["definition"]) for topic in topics}


class RecollectionContract(unittest.TestCase):
    def test_only_joined_taught_and_fixed_heldout_control(self):
        a = taught()
        plan = R.build_plan([a, taught("unjoined")], join(a), screen("dragonfly"),
                            [control(), control("notheld")])
        self.assertEqual([x["topic"] for x in plan["taught"]], ["caterpillar"])
        self.assertEqual([x["topic"] for x in plan["control"]], ["dragonfly"])
        self.assertEqual(plan["taught"][0]["exposure"], "round_mix_membership_only")

    def test_actual_kept_draw_receipt_excludes_unsampled_row(self):
        a = taught()
        self.assertFalse(R.build_plan([a], join(a), screen("dragonfly"),
                                      [control()], kept_draws={})["taught"])
        result = R.build_plan([a], join(a), screen("dragonfly"), [control()],
                              kept_draws={"b"*64: 3})
        self.assertEqual(result["taught"][0]["kept_applied_draws"], 3)
        self.assertEqual(result["taught"][0]["exposure"], "round_kept_optimizer_draws")

    def test_existing_study_requires_one_exact_join_and_retained_draw(self):
        a = taught()
        j = join(a)
        rec = j["rows"][0]
        rec.update(status="already_in_mix", pool_repeats=1, mix_row_sha256s=[R.row_sha(a)])
        def plan(kept):
            return R.build_plan([a], j, screen("dragonfly"), [control()], kept_draws=kept)["taught"]
        self.assertFalse(plan(None))
        self.assertFalse(plan({}))
        self.assertEqual(plan({"b"*64: 1})[0]["topic"], "caterpillar")
        rec.update(pool_repeats=2)
        self.assertFalse(plan({"b"*64: 1}))

    def test_historically_overlapping_control_is_insufficient(self):
        a = taught()
        oracle = screen("dragonfly")
        result = R.build_plan([a], join(a), oracle, [control()], historic=oracle)
        self.assertFalse(result["taught"])
        self.assertEqual(result["control_counts"]["historical_excluded"], 1)
        self.assertEqual(result["control_counts"]["eligible"], 0)
        self.assertEqual(result["unpaired_taught"], 1)

    def test_real_immutable_historical_audit_blocks_each_overlap(self):
        root = Path(__file__).resolve().parents[1]
        source = root / "evidence/zeref-self-study/heldout-hashes.json"
        history = root / "evidence/zeref-self-study/historical-exclusions-032164860882.json"
        oracle = R.load_screen(source)
        excluded = R.historical_exclusions(history, oracle, R.sha_bytes(source.read_bytes()))
        self.assertEqual(len(excluded), 248)
        self.assertTrue(all(not R.control_hash_allowed(h, oracle, set(), excluded)
                            for h in excluded))
        self.assertTrue(R.control_hash_allowed(next(iter(oracle-excluded)), oracle, set(), excluded))
        with TemporaryDirectory() as folder:
            target = Path(folder)/"tampered.json"
            doc = json.loads(history.read_text())
            doc["sources"][0]["hashes"].pop()
            target.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                R.historical_exclusions(target, oracle, R.sha_bytes(source.read_bytes()))

    def test_reject_missing_source_or_mix_or_screen(self):
        a = taught()
        j = join(a)
        with self.assertRaises(ValueError):
            R.build_plan([], j, screen("dragonfly"), [control()])
        with self.assertRaises(ValueError):
            R.build_plan([a], j, set(), [control()])
        with self.assertRaises(ValueError):
            R.build_plan([a], {**j, "source_commit": "branch"}, screen("dragonfly"), [control()])
        with self.assertRaises(ValueError):
            R.build_plan([a], j, screen("dragonfly", "caterpillar"), [control()])

    def test_excluded_control_and_already_joined(self):
        a = taught()
        collision = {"user": "  WHAT DOES DRAGONFLY mean ?", "assistant": "Something"}
        plan = R.build_plan([a, collision], join(a), screen("dragonfly"), [control()])
        self.assertFalse(plan["taught"])
        j = join(a)
        j["rows"][0]["status"] = "already_in_mix"
        self.assertFalse(R.build_plan([a], j, screen("dragonfly"), [control()])["taught"])

    def test_same_prompt_seed_raw_text_and_separate_exact_score(self):
        a = taught()
        plan = R.build_plan([a], join(a), screen("dragonfly"), [control()])
        calls = []
        raw = " " + a["assistant"]
        def fake(role, prompt, seed):
            calls.append((role, prompt, seed))
            return raw if role == "candidate" and "caterpillar" in prompt else " Unknown.  "
        result = R.evaluate(plan, fake)
        self.assertEqual(len(calls), 20)
        self.assertEqual([x[1:] for x in calls[:10]], [x[1:] for x in calls[10:]])
        self.assertEqual(result["verbatim"]["candidate"]["taught"][2]["reply"], raw)
        self.assertTrue(result["verbatim"]["candidate"]["taught"][2]["hit"])
        self.assertFalse(result["verbatim"]["candidate"]["taught"][2]["exact_verbatim_reference"])
        self.assertEqual(result["differences"]["definition"]["difference_in_differences"], 1.0)
        self.assertEqual(result["differences"]["definition"]["candidate_taught_minus_control"], 1.0)

    def test_failed_generation_not_counted_as_miss_or_success(self):
        a = taught()
        plan = R.build_plan([a], join(a), screen("dragonfly"), [control()])
        def fake(role, prompt, seed):
            if role == "candidate":
                raise RuntimeError("no engine")
            return " Unknown."
        result = R.evaluate(plan, fake)
        self.assertIsNone(result["differences"]["all"])
        self.assertEqual(result["summary"]["candidate"]["taught"]["all"]["scored"], 0)

    def test_round_entrypoint_produces_model_bound_receipt(self):
        a = taught()
        with TemporaryDirectory() as folder:
            d = Path(folder)
            mix = (json.dumps(a) + "\n").encode()
            values = {"join": join(a), "report": {"recipe": {
                "chat_mix_sha256": R.sha_bytes(mix)}, "candidate_checkpoint_sha256": "c"*64,
                "real_cpu_optimizer_steps_this_run": 2, "candidate_training_steps": 56626},
                "pin_manifest": {"checkpoint_sha256": "d"*64},
                "screen": {"hashes": sorted(screen("dragonfly"))}}
            files = {}
            for name, val in values.items():
                files[name] = d/name
                files[name].write_text(json.dumps(val))
            files["mix"] = d/"mix"
            files["mix"].write_bytes(mix)
            files["shelf"] = d/"shelf"
            files["shelf"].write_text(json.dumps(control())+"\n")
            args = SimpleNamespace(**files, historical=d/"historic", limit=1, pin=d/"pin",
                                   candidate=d/"candidate", out=d/"receipt.json")
            class Fake:
                def complete(self, prompt, **kwargs):
                    return " A test reply."
            args.historical.write_text("{}")
            with patch.object(R, "historical_exclusions", return_value=set()), \
                    patch.object(R, "load_verified_engine", return_value=Fake()) as model:
                receipt = R.run(args)
            self.assertEqual(model.call_args_list[0].args, (args.pin, "d"*64))
            self.assertEqual(model.call_args_list[1].args, (args.candidate, "c"*64))
            self.assertEqual(receipt["status"], "measured")
            self.assertEqual(receipt["chat_mix_sha256"], R.sha_bytes(mix))
            self.assertEqual(receipt["optimizer_steps"], 2)
            self.assertFalse(receipt["gate_input"])
            self.assertEqual(json.loads(args.out.read_text()), receipt)
            args.out = d/"insufficient.json"
            with patch.object(R, "historical_exclusions", return_value=screen("dragonfly")), \
                    patch.object(R, "load_verified_engine") as model:
                insufficient = R.run(args)
            self.assertEqual(insufficient["status"], "insufficient")
            model.assert_not_called()

    def test_round_mismatch_writes_unmeasured_and_never_overwrites(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            files = {}
            for name, value in (("join", {}), ("report", {"recipe":{"chat_mix_sha256":"x"}}),
                                ("pin_manifest", {}), ("mix", {})):
                files[name] = d / name
                files[name].write_text(json.dumps(value))
            args = SimpleNamespace(**files, out=d/"receipt.json")
            with patch.object(R, "load_verified_engine") as model:
                receipt = R.run(args)
                self.assertEqual(receipt["status"], "unmeasured")
                self.assertIn("mix hash mismatch", receipt["reason"])
                model.assert_not_called()
                original = args.out.read_bytes()
                with self.assertRaises(FileExistsError):
                    R.run(args)
                self.assertEqual(original, args.out.read_bytes())

if __name__ == "__main__":
    unittest.main()
