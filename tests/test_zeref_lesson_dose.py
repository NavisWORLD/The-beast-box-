import unittest

from scripts.zeref_lesson_dose import Exposure, link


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
