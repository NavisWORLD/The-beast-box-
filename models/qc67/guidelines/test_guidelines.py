#!/usr/bin/env python3
"""Tests for the Rawrphos kit guideline registry validator and drift logic.

Offline only: network drift is exercised through injected fake fetchers, so
these tests never touch Hugging Face.
"""
import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as kit  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_pins():
    with open(os.path.join(HERE, "..", "pins.json"), "r",
              encoding="utf-8") as fh:
        return json.load(fh)


class RegistryValidationTest(unittest.TestCase):
    def setUp(self):
        self.registry = load("registry.json")
        self.pins = load_pins()

    def test_real_registry_validates_against_real_pins(self):
        self.assertEqual(kit.validate_registry(self.registry, self.pins), [])

    def test_summary_counts_are_honest(self):
        counts = {status: 0 for status in kit.STATUSES}
        for entry in self.registry["guidelines"]:
            counts[entry["status"]] += 1
        self.assertEqual(self.registry["summary"]["by_status"], counts)
        self.assertEqual(self.registry["summary"]["total"],
                         len(self.registry["guidelines"]))
        # The census must keep its dead and null rows; dropping them to look
        # healthier is exactly what this registry exists to prevent.
        self.assertGreaterEqual(counts["dead"], 5)
        self.assertGreaterEqual(counts["null"], 3)

    def test_dead_channels_and_nulls_are_registered(self):
        titles = " ".join(e["title"].lower()
                           for e in self.registry["guidelines"])
        for channel in ("arousal", "phase", "velocity", "entanglement",
                        "face_detected"):
            self.assertIn(channel, titles)
        null_ids = [e["id"] for e in self.registry["guidelines"]
                    if e["status"] == "null"]
        self.assertGreaterEqual(len(null_ids), 3)

    def test_tampered_pinned_hash_fails(self):
        bad = copy.deepcopy(self.registry)
        for entry in bad["guidelines"]:
            if entry["source"]["hash_origin"] == "pins":
                entry["source"]["sha256"] = "0" * 64
                break
        errors = kit.validate_registry(bad, self.pins)
        self.assertTrue(any("must equal pins hash" in e for e in errors))

    def test_moved_head_without_pins_update_fails(self):
        bad = copy.deepcopy(self.registry)
        bad["hf_revision"] = "a" * 40
        errors = kit.validate_registry(bad, self.pins)
        self.assertTrue(any("head move" in e for e in errors))

    def test_duplicate_id_and_missing_bound_fail(self):
        bad = copy.deepcopy(self.registry)
        bad["guidelines"][1]["id"] = bad["guidelines"][0]["id"]
        bad["guidelines"][2]["bound"] = ""
        errors = kit.validate_registry(bad, self.pins)
        self.assertTrue(any("duplicate id" in e for e in errors))
        self.assertTrue(any("bound" in e for e in errors))

    def test_unpinned_source_cannot_claim_pin_hash(self):
        bad = copy.deepcopy(self.registry)
        for entry in bad["guidelines"]:
            if entry["source"]["hash_origin"] == "unpinned":
                entry["source"]["hash_origin"] = "pins"
                entry["source"]["sha256"] = "b" * 64
                break
        errors = kit.validate_registry(bad, self.pins)
        self.assertTrue(errors)


class ManifestExtractionTest(unittest.TestCase):
    def test_mapping_shape(self):
        manifest = {"files": {"weights/phos.pt": "a" * 64}}
        self.assertEqual(kit.extract_manifest_hashes(manifest),
                         {"weights/phos.pt": "a" * 64})

    def test_list_of_objects_shape(self):
        manifest = {"entries": [
            {"path": "architecture/cosmos_phi_cst.py", "sha256": "c" * 64},
            {"name": "weights/samgo_weights.pt", "hash": "d" * 64},
        ]}
        found = kit.extract_manifest_hashes(manifest)
        self.assertEqual(found["architecture/cosmos_phi_cst.py"], "c" * 64)
        self.assertEqual(found["weights/samgo_weights.pt"], "d" * 64)

    def test_nested_object_shape(self):
        manifest = {"weights": {"phos.pt": {"sha256": "e" * 64, "bytes": 3}}}
        found = kit.extract_manifest_hashes(manifest)
        self.assertIn("e" * 64, found.values())


class DriftComparisonTest(unittest.TestCase):
    def setUp(self):
        self.registry = load("registry.json")
        self.pins = load_pins()
        self.kit_files = kit.pinned_kit_files(self.pins)

    def test_original_54d_files_excluded_from_kit_drift(self):
        self.assertTrue(all(not p.startswith("original_54d/")
                            for p in self.kit_files))
        self.assertEqual(len(self.kit_files), 5)

    def test_exact_manifest_passes(self):
        results = kit.compare_manifest(self.pins, dict(self.kit_files))
        self.assertTrue(all(r["match"] for r in results))

    def test_mismatch_and_absence_fail_closed(self):
        hashes = dict(self.kit_files)
        hashes["weights/phos.pt"] = "0" * 64
        del hashes["weights/samgo_weights.pt"]
        results = {r["path"]: r
                   for r in kit.compare_manifest(self.pins, hashes)}
        self.assertFalse(results["weights/phos.pt"]["match"])
        self.assertFalse(results["weights/samgo_weights.pt"]["match"])
        self.assertEqual(results["weights/samgo_weights.pt"]["matched_by"],
                         "absent")

    def test_unique_basename_fallback_is_recorded(self):
        hashes = {p.rsplit("/", 1)[-1]: sha
                  for p, sha in self.kit_files.items()}
        results = kit.compare_manifest(self.pins, hashes)
        self.assertTrue(all(r["match"] for r in results))
        self.assertTrue(all(r["matched_by"] == "unique_basename"
                            for r in results))

    def fake_fetch_factory(self, head=None, manifest=None, fail=False):
        revision = self.pins["hf_revision"]
        if manifest is None:
            files = dict(self.kit_files)
            # Orphan entries are receipted from the same manifest; a
            # matching manifest carries a hash for each of them.
            for entry in kit.ORPHAN_KIT_ENTRIES:
                files[entry] = "a" * 64
            manifest = {"files": files}

        def fetch(url):
            if fail:
                raise RuntimeError("unreachable after 3 attempts: HTTP 429")
            if "/api/models/" in url:
                return {"sha": head or revision}, 1
            return manifest, 1
        return fetch

    def test_drift_pass_with_matching_heads_and_manifest(self):
        receipt, ok = kit.drift_check(self.registry, self.pins,
                                      fetch=self.fake_fetch_factory())
        self.assertTrue(ok)
        self.assertEqual(receipt["status"], "pass")
        for repo in receipt["repos"].values():
            self.assertTrue(repo["head_matches_pin"])
            self.assertTrue(all(f["match"] for f in repo["manifest_files"]))

    def test_orphan_manifest_hashes_recorded_and_missing_fails(self):
        hashes = {entry: "b" * 64 for entry in kit.ORPHAN_KIT_ENTRIES}
        results = kit.orphan_manifest_hashes(hashes)
        self.assertTrue(all(r["match"] for r in results))
        self.assertTrue(all(r["status"] == "ORPHAN_NOT_CONSUMED"
                            for r in results))
        del hashes["cosmos_born.pt"]
        results = {r["entry"]: r
                   for r in kit.orphan_manifest_hashes(hashes)}
        self.assertFalse(results["cosmos_born.pt"]["match"])
        self.assertEqual(results["cosmos_born.pt"]["matched_by"], "absent")
        receipt, ok = kit.drift_check(
            self.registry, self.pins,
            fetch=self.fake_fetch_factory(
                manifest={"files": dict(self.kit_files)}))
        self.assertFalse(ok)
        self.assertTrue(any("orphan manifest entry missing" in n
                            for n in receipt["notes"]))

    def test_drift_fails_when_head_moved(self):
        receipt, ok = kit.drift_check(
            self.registry, self.pins,
            fetch=self.fake_fetch_factory(head="f" * 40))
        self.assertFalse(ok)
        self.assertTrue(any("owner approval" in n
                            for n in receipt["notes"]))

    def test_drift_fails_closed_when_hf_unreachable(self):
        receipt, ok = kit.drift_check(
            self.registry, self.pins,
            fetch=self.fake_fetch_factory(fail=True))
        self.assertFalse(ok)
        self.assertEqual(receipt["status"], "fail")
        self.assertTrue(any("failing closed" in n
                            for n in receipt["notes"]))


if __name__ == "__main__":
    unittest.main()
