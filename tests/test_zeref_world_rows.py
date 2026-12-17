import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_world_rows import world_rows, load


def test_absent_feeds_add_nothing():
    assert world_rows(None) == [] and world_rows({}) == [] and load("/no/such/file") == []


def test_labels_and_no_heartbeat():
    snap = {
        "diary": {
            "recent": [
                {"tick": 2, "place": "Echo Prism", "mood": "content"},
                {"tick": 1, "place": "Tidewell"},
            ],
            "stage_name": "Void Moonwraith",
            "birth_spark": {"provider": "IBM Quantum"},
        },
        "live": {
            "links": {
                "liveTick": {"state": "STALE", "signals": {"energy": 1}},
                "spark": {"state": "CONNECTED", "tick": 9},
            }
        },
    }
    rows = world_rows(snap)
    text = " ".join(row["assistant"] for row in rows)
    assert "RECORDED" in text and "SIMULATED" in text and "energy" not in text
    assert "heart" not in text.lower() and "not a real feeling" in text


def test_github_onyxx_ledger_parses_actual_nested_cycle_schema():
    snap = {
        "onyxx_cycles": [
            {
                "tick": 7,
                "appetite": {"study": {"topic": "prime numbers"}},
                "experiment": {
                    "physics": {
                        "energy_measured": 1.25,
                        "entropy54": 3.5,
                        "execution_mode": "local-numerical-simulation",
                        "simulated": True,
                    }
                },
                "her54": {"simulated": True},
            },
            {
                "tick": 8,
                "experiment": {
                    "physics": {
                        "energy_measured": 2.0,
                        "entropy54": 4.0,
                        "execution_mode": "local-numerical-simulation",
                        "simulated": True,
                    }
                },
            },
            {
                "tick": "bad",
                "experiment": {"physics": {"energy_measured": 999, "simulated": True}},
            },
            {
                "tick": 9,
                "experiment": {
                    "physics": {
                        "energy_measured": float("nan"),
                        "entropy54": float("inf"),
                        "simulated": True,
                    }
                },
            },
            {
                "tick": 10,
                "experiment": {
                    "physics": {
                        "energy_measured": 999,
                        "entropy54": 999,
                        "execution_mode": "physical-hardware",
                        "simulated": False,
                    }
                },
            },
        ]
    }
    rows = world_rows(snap)
    text = " ".join(row["assistant"] for row in rows)
    assert len(rows) == 3
    assert "prime numbers" in text
    assert "local numerical simulation" in text
    assert "not physical measurements" in text
    assert all(row["source"].endswith("onyxx-cycles.jsonl") for row in rows)
    assert "999" not in text
