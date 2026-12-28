"""Talk copy shape: training rows match Talk assembly, probe report only.

Lane F, 2026-12-26. Serving Talk prompts carry senses, lesson, and
teacher blocks, resident history, and a grounded scaffold. These tests
pin that the copy training rows are built by assemble_talk_messages
itself, that the answer label equals the senses block label, that
heldout and gate prompts stay out, and that the candidate probe can
never move the gate decision.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from scripts.zeref_served_shape import (
    TALK_COPY_SECRET_WORDS,
    TALK_COPY_SOURCE,
    build_talk_copy_rows,
    encode_chat_row,
    load_forbidden_texts,
    render_prompt,
    score_talk_copy_reply,
    talk_copy_manifest,
    talk_copy_probe_cases,
    talk_copy_probe_receipt,
)
from scripts.zeref_talk_github import assemble_talk_messages
from scripts.zeref_talk_teacher import heldout_prompt_hashes, prompt_is_heldout

ROOT = Path(__file__).resolve().parents[1]
LABEL_RE = re.compile(r"Senses (MEASURED|DERIVED|SIMULATED|CARRIED)\b|World (DERIVED)\b")


def _encode(text, add_bos=False, add_eos=False):
    count = max(1, (len(text) + 19) // 20)
    ids = list(range(3, 3 + count))
    if add_bos:
        ids = [1] + ids
    if add_eos:
        ids = ids + [2]
    return ids


class TalkCopyShapeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.forbidden = load_forbidden_texts(ROOT)
        cls.hashes = heldout_prompt_hashes()
        cls.rows = [r for r in build_talk_copy_rows(cls.forbidden, cls.hashes)
                    if "browser_copy_provenance" not in r]

    def test_rows_cover_every_copy_kind(self):
        manifest = talk_copy_manifest(self.rows)
        self.assertEqual(manifest["source"], TALK_COPY_SOURCE)
        self.assertGreaterEqual(manifest["rows"], 200)
        for kind in ("secret", "senses", "teacher", "lesson", "combined",
                     "combined_long", "control_senses", "control_teacher",
                     "control_secret"):
            self.assertGreater(manifest["by_kind"][kind], 0, kind)
        self.assertEqual(manifest["teacher_label"], "TEACHER_NOT_BEAST_VOICE")

    def test_shape_parity_with_talk_assembly(self):
        for row in self.rows:
            inputs = row["talk_inputs"]
            rebuilt, _stats = assemble_talk_messages(
                inputs["history"], inputs["text"],
                senses_block=inputs["senses_block"],
                lesson_block=inputs["lesson_block"],
                teacher_block=inputs["teacher_block"])
            self.assertEqual(rebuilt, row["messages"], row["copy_kind"])
            self.assertEqual(row["messages"][-1],
                             {"role": "user", "content": row["user"]})
            self.assertTrue(render_prompt(row["messages"]).endswith("\nassistant:"))

    def test_block_order_matches_serving(self):
        full = [row for row in self.rows
                if row["talk_inputs"]["senses_block"]
                and row["talk_inputs"]["lesson_block"]
                and row["talk_inputs"]["teacher_block"]]
        self.assertTrue(full)
        for row in full:
            contents = [m["content"] for m in row["messages"]]
            senses_at = contents.index(row["talk_inputs"]["senses_block"])
            lesson_at = contents.index(row["talk_inputs"]["lesson_block"])
            teacher_at = contents.index(row["talk_inputs"]["teacher_block"])
            self.assertLess(senses_at, lesson_at)
            self.assertLess(lesson_at, teacher_at)
            self.assertLess(teacher_at, len(contents) - 1)
        scaffolded = [row for row in self.rows
                      if any(m["content"].startswith("Grounded facts")
                             for m in row["messages"]
                             if m["role"] == "system")]
        self.assertTrue(scaffolded)
        for row in scaffolded:
            # Scaffold sits immediately before the final user turn.
            self.assertEqual(row["messages"][-2]["role"], "system")
            self.assertTrue(
                row["messages"][-2]["content"].startswith("Grounded facts"))

    def test_answer_label_equals_senses_block_label(self):
        checked = 0
        for row in self.rows:
            block = row["talk_inputs"]["senses_block"]
            if row["copy_kind"] not in ("senses", "combined") or not block:
                continue
            match = LABEL_RE.search(block)
            self.assertIsNotNone(match, block)
            label = match.group(1) or match.group(2)
            self.assertEqual(row["expected"] if row["copy_kind"] == "senses"
                             else label, label)
            self.assertIn(label, row["assistant"])
            checked += 1
        self.assertGreaterEqual(checked, 60)

    def test_secret_words_vary_and_probe_word_never_trains(self):
        secrets = [row["expected"] for row in self.rows
                   if row["copy_kind"] == "secret"]
        self.assertEqual(set(secrets), set(TALK_COPY_SECRET_WORDS))
        self.assertNotIn("sunflower", TALK_COPY_SECRET_WORDS)
        for row in self.rows:
            self.assertNotIn("sunflower", row["assistant"].lower())
            self.assertIn(row["expected"].lower(), row["assistant"].lower()
                          ) if row["copy_kind"] in ("secret", "combined") else None

    def test_teacher_answer_word_only_in_teacher_block(self):
        for row in self.rows:
            if row["copy_kind"] != "teacher":
                continue
            block = row["talk_inputs"]["teacher_block"]
            self.assertIn("TEACHER_NOT_BEAST_VOICE", block)
            self.assertIn(row["expected"], block)
            self.assertIn(row["expected"], row["assistant"])
            elsewhere = " ".join(
                [row["user"]]
                + [turn["content"] for turn in row["talk_inputs"]["history"]]
                + [row["talk_inputs"]["senses_block"] or "",
                   row["talk_inputs"]["lesson_block"] or ""])
            self.assertNotIn(row["expected"], elsewhere)
        for row in self.rows:
            if row["copy_kind"] == "lesson":
                self.assertTrue(row["talk_inputs"]["lesson_block"].startswith(
                    "Teacher lesson she learned earlier "
                    "(TEACHER, not her words): "))

    def test_controls_teach_no_invented_label_or_fact(self):
        for row in self.rows:
            if row["copy_kind"] == "control_senses":
                self.assertIsNone(row["talk_inputs"]["senses_block"])
                self.assertIsNone(re.search(
                    r"\b(MEASURED|DERIVED|SIMULATED|CARRIED)\b",
                    row["assistant"]))
            if row["copy_kind"] in ("control_teacher", "control_secret"):
                self.assertIn("do not", row["assistant"].lower())

    def test_heldout_and_gate_prompts_excluded(self):
        for row in self.rows:
            for message in row["messages"]:
                if message["role"] != "user":
                    continue
                self.assertNotIn(message["content"].strip().lower(),
                                 self.forbidden)
                self.assertFalse(
                    prompt_is_heldout(message["content"], self.hashes),
                    message["content"])
        # A forbidden current question drops its rows whole.
        victim = self.rows[0]["user"]
        screened = build_talk_copy_rows(
            set(self.forbidden) | {victim.strip().lower()}, self.hashes)
        self.assertLess(len([r for r in screened
                             if "browser_copy_provenance" not in r]), len(self.rows))
        self.assertNotIn(victim, [row["user"] for row in screened])

    def test_encode_preserves_shape_and_never_falls_back_plain(self):
        for row in self.rows:
            example = encode_chat_row(_encode, row)
            self.assertIsNotNone(example, row["copy_kind"])
            self.assertTrue(example["served_shape"])
            self.assertTrue(example["talk_copy"])
            self.assertEqual(example["messages"], row["messages"])
            self.assertEqual(example["source"], TALK_COPY_SOURCE)
        # Over the cap, a copy row drops whole. Plain fallback would
        # train the answer with no labelled context to copy from.
        self.assertIsNone(encode_chat_row(_encode, self.rows[0], limit=4))

    def test_recipe_weight_is_bounded_by_kind(self):
        from scripts.zeref_training_recipe import (
            TALK_COPY_CONTROL_WEIGHT, TALK_COPY_WEIGHT, is_talk_copy_row,
            row_fresh_weight, talk_copy_receipt)
        self.assertEqual(TALK_COPY_WEIGHT, 6.0)
        self.assertTrue(is_talk_copy_row(self.rows[0]))
        by_kind = {}
        for row in self.rows:
            by_kind.setdefault(row["copy_kind"], row)
        self.assertEqual(row_fresh_weight(by_kind["secret"], 20.0), 12.0)
        self.assertEqual(row_fresh_weight(by_kind["combined_long"], 20.0), 12.0)
        self.assertEqual(row_fresh_weight(by_kind["senses"], 20.0), 8.0)
        self.assertEqual(
            row_fresh_weight(by_kind["control_secret"], 20.0),
            TALK_COPY_CONTROL_WEIGHT)
        self.assertLess(
            row_fresh_weight(by_kind["control_secret"], 20.0),
            row_fresh_weight(by_kind["secret"], 20.0))
        receipt = talk_copy_receipt(self.rows)
        self.assertEqual(receipt["talk_copy_rows"], len(self.rows))
        self.assertEqual(receipt["talk_copy_weight"], 6.0)
        self.assertEqual(
            receipt["talk_copy_weights_by_kind"]["secret"]["weight"], 12.0)
        self.assertEqual(
            receipt["talk_copy_weights_by_kind"]["control_secret"]["weight"],
            TALK_COPY_CONTROL_WEIGHT)

    def test_long_shape_rows_carry_every_section_inside_ceiling(self):
        rows = [row for row in self.rows if row["copy_kind"] == "combined_long"]
        self.assertEqual(len(rows), 16)
        for row in rows:
            inputs = row["talk_inputs"]
            self.assertTrue(inputs["senses_block"])
            self.assertTrue(inputs["lesson_block"])
            self.assertTrue(inputs["teacher_block"])
            contents = [m["content"] for m in row["messages"]]
            self.assertTrue(any(c.startswith("Earlier in this conversation")
                                for c in contents))
            self.assertTrue(any(c.startswith("Grounded facts")
                                for c in contents))
            self.assertLessEqual(
                len(render_prompt(row["messages"]).encode("utf-8")), 2600)
            self.assertIn(row["expected"], row["assistant"])


class TalkCopyProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = build_talk_copy_rows(set(), set())
        cls.cases = talk_copy_probe_cases()

    def test_probe_held_out_of_authoring(self):
        training_questions = {row["user"].strip().lower()
                              for row in self.rows}
        for case in self.cases:
            self.assertNotIn(case["user"].strip().lower(),
                             training_questions)
        training_secrets = {row["expected"] for row in self.rows
                            if row["copy_kind"] in ("secret", "combined")}
        for word in ("quilt", "saffron", "willow", "lagoon", "volcano"):
            self.assertNotIn(word, training_secrets)
            self.assertNotIn(word, TALK_COPY_SECRET_WORDS)

    def test_probe_cases_use_talk_assembly(self):
        for case in self.cases:
            inputs = case["talk_inputs"]
            rebuilt, _stats = assemble_talk_messages(
                inputs["history"], inputs["text"],
                senses_block=inputs["senses_block"],
                lesson_block=inputs["lesson_block"],
                teacher_block=inputs["teacher_block"])
            self.assertEqual(rebuilt, case["messages"], case["kind"])

    def test_probe_scoring_and_receipt(self):
        pools = []
        for case in self.cases:
            if case["expected"] == "no_label":
                pools.append(["I sense light and sound. Rawr.",
                              "SIMULATED. Rawr."])
            elif case["expected"] == "unknown":
                pools.append(["I do not know yet. Rawr.", "It is banana."])
            else:
                pools.append([" ".join(case["expected"]) + ". Rawr.",
                              "I like flowers. Rawr."])
        receipt = talk_copy_probe_receipt(self.cases, pools)
        self.assertTrue(receipt["report_only"])
        self.assertFalse(receipt["gate_input"])
        self.assertFalse(receipt["selection_input"])
        self.assertEqual(receipt["pool_draws"], len(self.cases) * 2)
        self.assertEqual(receipt["pool_hits"], len(self.cases))
        self.assertEqual(receipt["cases_any_hit"], len(self.cases))
        self.assertTrue(score_talk_copy_reply(
            {"expected": ["quilt"]}, "I remember quilt. Rawr."))
        self.assertFalse(score_talk_copy_reply(
            {"expected": "no_label"}, "MEASURED. Rawr."))

    def test_probe_cannot_move_gate_decision(self):
        guard = {"chat": True, "retention": True, "character": False}
        before = all(guard.values())
        receipt = talk_copy_probe_receipt(
            self.cases, [["nope"] for _case in self.cases])
        # The receipt is report data only. Gate math reads guard alone.
        self.assertEqual(all(guard.values()), before)
        self.assertFalse(receipt["gate_input"])
        source = (ROOT / "scripts" / "zeref_continuation_006.py").read_text()
        accepted_at = source.index("accepted=technical_passed(technical_gate)")
        probe_at = source.index("talk_copy_probe=talk_copy_candidate_probe")
        self.assertLess(accepted_at, probe_at)
        guard_block = source[source.index("guard={"):accepted_at]
        self.assertNotIn("talk_copy", guard_block)
        self.assertNotIn("talk_copy", source[source.index(
            "def select_candidate"):] if "def select_candidate" in source
            else "")


if __name__ == "__main__":
    unittest.main()

class BrowserShortNoteTest(unittest.TestCase):
    def test_synthetic_short_note_reaches_screened_pool(self):
        forbidden = load_forbidden_texts(ROOT)
        hashes = heldout_prompt_hashes()
        all_rows = build_talk_copy_rows(forbidden, hashes)
        rows = [r for r in all_rows if r["copy_kind"].endswith("short_note")]
        self.assertEqual(len(rows), 32)
        for pos, ctrl in zip(rows[::2], rows[1::2]):
            self.assertEqual(pos["label"], "SIMULATED")
            self.assertEqual(ctrl["label"], "SIMULATED")
            self.assertEqual(pos["user"], ctrl["user"])
            self.assertNotIn(pos["user"].strip().lower(), forbidden)
            self.assertFalse(prompt_is_heldout(pos["user"], hashes))
            self.assertNotIn(pos["expected"], render_prompt(ctrl["messages"]))
            self.assertIn(pos["expected"], render_prompt(pos["messages"]))
            self.assertEqual(pos["browser_copy_provenance"]["variant"], "short_note")
            for row in (pos, ctrl):
                e = encode_chat_row(_encode, row)
                self.assertEqual(e["messages"], row["messages"])
                self.assertTrue(e["served_shape"] and e["talk_copy"])
        filtered = build_talk_copy_rows(forbidden | {rows[0]["user"].lower()}, hashes)
        self.assertEqual(sum(r["copy_kind"].endswith("short_note") for r in filtered), 30)
