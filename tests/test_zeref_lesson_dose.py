import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from scripts.zeref_lesson_dose import Exposure, link, recall_feedback, bind_recall_plain, bind_recall_variants


class DoseTest(unittest.TestCase):
    def test_reservation_does_not_count_rejected_or_rolled_back_updates(self):
        def sample(i):
            src = "zeref-self-study-taught" if not i else "zeref-talk-teacher"
            row = dict(source=src, label="TAUGHT", user=f"Item {i}", assistant="A definition",
                       origin="https://en.wiktionary.org/wiki/test", license="CC-BY-SA-4.0")
            entry = {"source": src}
            link(row, entry, "a" * 64 if not i else None)
            return entry
        pool = list(map(sample, range(207)))
        exposure = Exposure(pool, [20] * len(pool))
        ordinary = [{} for _ in range(15)]
        batch = exposure.reserve(ordinary)
        self.assertEqual(batch[0], pool[0])
        self.assertEqual(batch, exposure.reserve(ordinary))
        self.assertEqual(len(batch), 15)
        for n in range(1, 70):
            exposure.commit(n, exposure.reserve(ordinary))
        rows = exposure.receipt(16)["rows"]
        self.assertTrue(all(r["applied_draws"] == 1 for r in rows.values()))
        self.assertEqual(sum(r["kept_draws"] for r in rows.values()), 48)
        self.assertEqual(exposure.reserve(ordinary), ordinary)
        with self.assertRaises(ValueError):
            Exposure([pool[0], pool[0]], None)

    def test_verified_miss_reuses_only_existing_study_row_within_budget(self):
        def sample(i):
            src = "zeref-self-study-taught"
            row = dict(source=src, label="TAUGHT", user=f"Item {i}", assistant="A definition",
                       origin="https://en.wiktionary.org/wiki/test", license="CC-BY-SA-4.0")
            entry = {"source": src}
            link(row, entry, hex(i)[2:].zfill(64))
            return entry
        pool = list(map(sample, range(3)))
        h = pool[1]["study_source_row_sha256"]
        e = Exposure(pool, [20]*3, {"status":"verified","targets":[h,"a"*64],"receipt_sha256":"b"*64})
        empty = [{} for _ in range(15)]
        for step in range(1,81):
            batch = e.reserve(empty, step)
            self.assertEqual(len(batch),15)
            tagged = [r for r in batch if r.get("recall_rehearsal")]
            if tagged:
                self.assertEqual(tagged[0]["study_source_row_sha256"],h)
                self.assertEqual(len(tagged),1)
            if step != 1:  # failed batch does not consume a rehearsal
                e.commit(step,batch)
        self.assertEqual(e.recall_counts[h],8)
        receipt=e.receipt(32)["recall_rehearsal"]
        self.assertEqual(receipt["kept"][h],7)
        self.assertEqual(receipt["evaluation_prompts_added"],0)
        self.assertEqual(receipt["eligible_source_rows"],[h])
        self.assertFalse(any(r.get("recall_rehearsal") for r in pool))

    def test_screened_served_shape_source_has_separate_plain_rehearsal(self):
        # Mirrors the real C137 join: an original public TAUGHT source already
        # in the shaped mix has a synthetic state descriptor and is tracked.
        h = "a"*64
        row = dict(source="zeref-self-study-taught", label="TAUGHT", user="Define a caterpillar.",
                   assistant="A caterpillar is a larval insect.", origin="https://en.wiktionary.org/wiki/caterpillar",
                   license="CC-BY-SA-4.0", served_shape=True, messages=[{"role":"system","content":"synthetic descriptor"}])
        entry = dict(source=row["source"], input=[7,8,9], target=[-100,8,9], state12=[0.2]*12, hidden={"input":[7],"target":[8]})
        link(row,entry,h)
        def encode(text, add_bos=False, add_eos=False):
            return ([1] if add_bos else [])+[ord(c)%200+3 for c in text]+([2] if add_eos else [])
        self.assertTrue(bind_recall_plain(row,entry,encode))
        plain=entry["recall_plain"]
        e=Exposure([entry], [20], {"status":"verified","targets":[h]})
        batch=e.reserve([{}]*15,1)
        self.assertEqual(len(batch),15)
        tagged=batch[0];self.assertTrue(tagged["recall_rehearsal"])
        self.assertEqual(tagged["input"],plain["input"]);self.assertEqual(tagged["target"],plain["target"])
        self.assertNotIn("state12",tagged);self.assertNotIn("hidden",tagged)
        self.assertEqual(tagged["lesson_id"],entry["lesson_id"])
        self.assertEqual(entry["input"],[7,8,9]);self.assertIn("state12",entry)
        self.assertEqual(e.recall_plain_reencoded,{h})
        e.commit(1,batch);self.assertEqual(e.receipt(1)["recall_rehearsal"]["kept"],{h:1})
        # Recorded source, unscreened row, and corrective copy still fail closed.
        for bad in (dict(row, recorded_cond62=[0]*62),dict(row,talk_copy=True),dict(row,label="CORRECTIVE_COPY")):
            copy=dict(entry);copy.pop("recall_plain")
            self.assertFalse(bind_recall_plain(bad,copy,encode))
        copy=dict(entry);copy.pop("recall_plain");copy.pop("study_source_row_sha256")
        self.assertFalse(bind_recall_plain(row,copy,encode))
        copy=dict(entry);copy["recorded_cond62"]=[0]*62
        self.assertEqual(Exposure([copy],None,{"status":"verified","targets":[h]}).recall_rows,{})

    def test_protected_lane_variants_bounded_and_never_copy_probe(self):
        from scripts.zeref_educational_screen import prompt_hash
        pool=[]
        def encode(text, add_bos=False, add_eos=False):
            return ([1] if add_bos else [])+[ord(c)%200+3 for c in text]+([2] if add_eos else [])
        occupied=set()
        for i, term in enumerate(("caterpillar", "cosmos", "passenger")):
            row=dict(source="zeref-self-study-taught", label="TAUGHT", mode="chat",
                     user=f"What does {term} mean?", assistant=f"The {term} is a definition.",
                     origin=f"https://en.wiktionary.org/wiki/{term}", license="CC-BY-SA-4.0")
            entry=dict(source=row["source"], input=[1,2], target=[-100,2])
            link(row,entry,hex(i)[2:].zfill(64))
            self.assertTrue(bind_recall_variants(row,entry,encode,occupied,gate_prompts=["A heldout gate prompt."]))
            pool.append(entry)
            bad=dict(entry,recorded_cond62=[0]*62)
            self.assertFalse(bind_recall_variants(row,bad,encode,occupied,gate_prompts=["A heldout gate prompt."]))
        denied=prompt_hash("Teach a newcomer about caterpillar.")
        recall={"status":"verified","targets":[r["study_source_row_sha256"] for r in pool],"probe_prompt_hashes":[denied]}
        e=Exposure(pool,[20]*3,recall,protected=True)
        ordinary=[{}]*15
        for step in range(1,11):
            batch=e.reserve(ordinary,step)
            tagged=[r for r in batch if r.get("recall_rehearsal")]
            self.assertEqual(len(batch),15)
            self.assertEqual(len(tagged),4)
            self.assertEqual(len({r["recall_variant_id"] for r in tagged}),4)
            self.assertNotIn(denied,[r["recall_variant_id"] for r in tagged])
            self.assertLessEqual(max(__import__("collections").Counter(r["study_source_row_sha256"] for r in tagged).values()),2)
            if step>1:e.commit(step,batch)
        receipt=e.receipt(5)["recall_rehearsal"]
        self.assertEqual(sum(receipt["applied"].values()),36)
        self.assertEqual(sum(receipt["kept"].values()),16)
        self.assertEqual(sum(receipt["variant_kept"].values()),16)
        self.assertEqual(receipt["evaluation_prompts_added"],0)
        self.assertFalse(any(r.get("recall_rehearsal") for r in pool))
        legacy=Exposure(pool,[20]*3,recall)
        self.assertEqual(len([r for r in legacy.reserve(ordinary,1) if r.get("recall_rehearsal")]),1)
        self.assertEqual(len([r for r in legacy.reserve(ordinary,2) if r.get("recall_rehearsal")]),0)

    def test_wrong_pin_or_tampered_receipt_never_enters_replay(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"receipt.json"
            pin={"training_steps":62064,"checkpoint_sha256":"a"*64}
            self.assertEqual(recall_feedback(p,pin)["targets"],[])
            p.write_text(json.dumps({"schema":"zeref-public-recollection/v1","pin_step":62063,
                                    "checkpoint_sha256":"a"*64}))
            self.assertEqual(recall_feedback(p,pin)["status"],"stale_or_mismatched")
            p.write_text(json.dumps({"schema":"zeref-public-recollection/v1","pin_step":62064,
                                    "checkpoint_sha256":"a"*64,"raw_receipt_json":"{}","raw_receipt_sha256":"b"*64}))
            self.assertEqual(recall_feedback(p,pin)["status"],"invalid")

    def test_same_copy_is_never_reserved_and_sampled_twice(self):
        row = dict(source="zeref-talk-copy-shape", user="Remember the word.",
                   assistant="Spring.", talk_copy=True)
        entry = {"source": row["source"]}
        link(row, entry)
        exposure = Exposure([entry], None)
        batch = exposure.reserve([{}, entry, {}, {}])
        self.assertEqual(len(batch), 4)
        self.assertEqual(batch.count(entry), 1)
        self.assertEqual(exposure.receipt(0)["rows"][entry["lesson_id"]]["kept_draws"], 0)

    def test_copy_rows_with_distinct_context_are_distinct_lessons(self):
        # Regression for cycle 123: senses copy rows repeat the same final
        # question and answer under different labelled sense blocks. They
        # are distinct encoded rows and must not collide in Exposure.
        entries = []
        for label in ("MEASURED", "SIMULATED"):
            row = dict(source="zeref-talk-copy-shape",
                       user="What do you sense right now?",
                       assistant="MEASURED. I sense light and sound. Rawr.",
                       talk_copy=True, copy_kind="senses",
                       messages=[{"role": "system", "content": label},
                                 {"role": "user", "content": "What do you sense right now?"}])
            entry = {"source": row["source"]}
            link(row, entry)
            entries.append(entry)
        self.assertNotEqual(entries[0]["lesson_id"], entries[1]["lesson_id"])
        exposure = Exposure(entries, None)
        self.assertEqual(len(exposure.receipt(0)["rows"]), 2)
        with self.assertRaises(ValueError):
            Exposure([entries[0], dict(entries[0])], None)

    def test_copy_exposure_receipts_by_kind_and_reserves_positive_first(self):
        entries = []
        for kind in ("control_secret", "browser_folded_secret", "secret"):
            row = dict(source="zeref-talk-copy-shape", user=f"Question {kind}?",
                       assistant="Answer. Rawr.", talk_copy=True,
                       copy_kind=kind,
                       messages=[{"role": "user", "content": f"Question {kind}?"}])
            entry = {"source": row["source"], "copy_kind": kind}
            link(row, entry)
            entries.append(entry)
        exposure = Exposure(entries, [2.0, 12.0, 12.0])
        batch = exposure.reserve([{}, {}, {}, {}])
        self.assertEqual(
            [row.get("copy_kind") for row in batch[:2]],
            ["secret", "browser_folded_secret"])
        exposure.commit(1, batch)
        receipt = exposure.receipt(1)
        self.assertEqual(receipt["copy_by_kind"]["secret"]["encoded_rows"], 1)
        self.assertEqual(receipt["copy_by_kind"]["secret"]["kept_draws"], 1)
        self.assertEqual(
            receipt["copy_by_kind"]["browser_folded_secret"]["sampling_weight"],
            12.0)
        self.assertEqual(
            receipt["copy_by_kind"]["control_secret"]["kept_draws"], 0)

    def test_protected_does_not_starve_new_teacher_and_copy(self):
        protected = []
        for i in range(3):
            row = dict(source="zeref-self-study-taught", label="TAUGHT", user=f"Define word{i}?",
                       assistant=f"The word{i} is a definition.", license="CC-BY-SA-4.0", origin="test")
            item = dict(source=row["source"], recall_original_id=f"original{i}",
                        recall_variants=[dict(recall_variant_id=f"alt{i}")])
            link(row, item, str(i)*64)
            protected.append(item)
        recall = dict(status="verified", targets=[r["study_source_row_sha256"] for r in protected])
        pool = protected.copy()
        for i in range(5):
            row = dict(source="zeref-talk-teacher", label="TAUGHT", user=f"Question {i}?",
                       assistant="New teacher lesson.", license="test", origin="fixture")
            item = dict(source=row["source"])
            link(row, item)
            pool.append(item)
        copy = dict(source="zeref-talk-copy-shape")
        link(dict(copy, talk_copy=True, user="Question?", assistant="Answer."), copy)
        e = Exposure(pool+[copy], None, recall, protected=True)
        reserved = e.reserve([{}]*15, 1)
        self.assertEqual(15, len(reserved))
        self.assertEqual(4, sum(bool(r.get("recall_rehearsal")) for r in reserved))
        self.assertEqual(2, sum(r.get("source") == "zeref-talk-teacher" for r in reserved))
        self.assertIn(copy, reserved)
        self.assertEqual(reserved, e.reserve([{}]*15, 2))  # skipped update
        e.commit(2, reserved)
        e.commit(3, e.reserve([{}]*15, 3))
        self.assertTrue(all(r["lesson_id"] in e.seen for r in pool[3:]))
        self.assertEqual(0, sum(r["kept_draws"] for r in e.receipt(1)["rows"].values()))
        small = Exposure(pool+[copy], None, recall, protected=True).reserve([{}]*4, 1)
        self.assertEqual(1, sum(bool(r.get("recall_rehearsal")) for r in small))
        self.assertEqual(1, sum(r.get("source") == "zeref-talk-teacher" for r in small))
