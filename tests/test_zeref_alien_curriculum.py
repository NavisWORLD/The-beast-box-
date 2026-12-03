import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("zeref_reader", ROOT / "scripts" / "zeref_reader.py")
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


class AlienCurriculumTests(unittest.TestCase):
    def test_curriculum_covers_major_knowledge_domains(self):
        required = {
            "mathematics", "natural_science", "life_science", "computing",
            "geography", "engineering", "philosophy", "arts", "society",
            "english", "history", "religion",
        }
        self.assertTrue(required.issubset(reader.SHELVES))
        self.assertTrue(all(reader.SHELVES[name] for name in required))

    def test_each_shelf_rotates_without_repeating_until_wrap(self):
        for name, topics in reader.SHELVES.items():
            first, cursor = reader.shelf_titles(name, {})
            second, _ = reader.shelf_titles(name, cursor)
            self.assertEqual(len(first), reader.PER_DAY[name])
            self.assertEqual(len(second), reader.PER_DAY[name])
            if len(topics) > reader.PER_DAY[name]:
                self.assertTrue(set(first).isdisjoint(second))

    def test_religion_lessons_keep_attribution(self):
        self.assertEqual(len(reader.RELIGIONS), len(set(name for name, _ in reader.RELIGIONS)))
        self.assertEqual(set(reader.BELIEVERS), {name for name, _ in reader.RELIGIONS})


if __name__ == "__main__":
    unittest.main()
