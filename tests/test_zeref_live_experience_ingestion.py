import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_experience_bridge as bridge
import zeref_experience_rows as rows


def record(step, prev=None):
    return bridge.make_record(
        qbeast_id="bb-deada969",
        origin="live_browser",
        episode="living-world",
        step=step,
        observation={
            "world_tick": step * 10,
            "biome": "heartwood_forest",
            "mood": None,
            "world_growth": "SIMULATED (Rigetti-style Bell simulator, seeded from recorded IBM counts)",
        },
        decision={"policy": "living-world-events/v1"},
        action={"key": "WAIT"},
        outcome={"kind": "new_life", "observed": True},
        reward={"kind": "computed_reward", "value": 0.5, "rule": "living-world-v1"},
        labels=[{"kind": "observed_outcome", "value": "new_life", "by": "living-world"}],
        source={"ref": "living-world/v1"},
        prev=prev,
    )


class LiveExperienceIngestionTests(unittest.TestCase):
    def test_complete_hash_chain_becomes_simulation_labeled_rows(self):
        first = record(1)
        second = record(2, first["hash"])
        exps = [
            {"kind": "live-experience", "record": second},
            {"kind": "live-experience", "record": first},
        ]
        verified = rows.verified_live_experiences(exps)
        self.assertEqual([r["step"] for r in verified], [1, 2])
        generated = rows.rows_from(exps, None, verified)
        live = [r for r in generated if r[0] == "living-world"]
        self.assertEqual(len(live), 2)
        self.assertIn("SIMULATED", live[0][2])
        self.assertIn("heartwood_forest", live[0][2])

    def test_broken_hash_chain_fails_closed(self):
        first = record(1)
        second = record(2, "f" * 64)
        exps = [
            {"kind": "live-experience", "record": first},
            {"kind": "live-experience", "record": second},
        ]
        self.assertEqual(rows.verified_live_experiences(exps), [])

    def test_wrong_identity_or_policy_is_not_admitted(self):
        first = record(1)
        first["decision"]["policy"] = "other-policy"
        first["hash"] = bridge.record_hash(first)
        exps = [{"kind": "live-experience", "record": first}]
        self.assertEqual(rows.verified_live_experiences(exps), [])

    def test_environment_event_is_not_recast_as_game_progress(self):
        first = record(1)
        self.assertFalse(first["real_game_progress"])
        self.assertEqual(first["action"]["key"], "WAIT")
        self.assertEqual(first["origin"], "live_browser")


if __name__ == "__main__":
    unittest.main()
