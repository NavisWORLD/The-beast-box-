"""Spark to weights: the live Spark scales the Hebbian learning rate.

The live Spark branch amplitude scales dt for the lived weights, so a
strong Spark learns faster and a quiet Spark learns slower. The factor
scales the WHOLE update term, so the equilibrium W = pre * post is
unchanged, and the [0, 1] clip stays. f is in [1, 2]; no live feed
means f is exactly 1, the plain lived-hebb-v1 rule.

Stdlib only, no network, no model. The live Spark feed is a synthetic
checkpoint dict validated by the bridge, never a real runner file.
"""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_appetite_loop as A  # noqa: E402
import zeref_onyxx_layer as O  # noqa: E402
import zeref_spark_live_bridge as B  # noqa: E402
from beastbox.lived_hebb import (  # noqa: E402
    DT_MAX,
    initial_weights,
    recorded_transition,
    update_weights,
)
from beastbox.spark_hebb import (  # noqa: E402
    SPARK_RATE_MAX,
    SPARK_RATE_MIN,
    clamp_factor,
    spark_rate_factor,
)
from tests.test_zeref_appetite_loop import EVENT  # noqa: E402

PRE = [0.3 + 0.05 * i for i in range(12)]
POST = [0.9 - 0.05 * j for j in range(12)]


def _dist_to_equilibrium(weights):
    total = 0.0
    for i in range(12):
        for j in range(12):
            diff = weights[i][j] - PRE[i] * POST[j]
            total += diff * diff
    return math.sqrt(total)


def _run_fixed(weights, steps, factor):
    for _ in range(steps):
        weights = update_weights(weights, PRE, POST, DT_MAX,
                                 spark_factor=factor)
    return weights


def _spark_state(amplitude: float) -> dict:
    """A synthetic live checkpoint whose branch amplitude is `amplitude`.

    N = amplitude * v along the bridge's leading direction, so the dot
    product N . v is exactly the amplitude.
    """
    v = B.leading_direction()
    return {"t": 123456, "N": [amplitude * x for x in v]}


def test_factor_is_bounded_and_defaults_to_plain_rule():
    assert spark_rate_factor(None) == 1.0
    assert spark_rate_factor(0.0) == 1.0
    assert spark_rate_factor(0.5) == pytest.approx(1.5)
    assert spark_rate_factor(1.0) == 2.0
    assert spark_rate_factor(-1.0) == 2.0
    assert spark_rate_factor(5.0) == 2.0
    assert spark_rate_factor(-5.0) == 2.0
    assert spark_rate_factor(float("nan")) == 1.0
    assert spark_rate_factor("not a number") == 1.0
    assert SPARK_RATE_MIN == 1.0
    assert SPARK_RATE_MAX == 2.0
    assert clamp_factor(0.5) == 1.0
    assert clamp_factor(3.0) == 2.0
    assert clamp_factor(1.5) == 1.5


def test_equilibrium_unchanged_under_strong_spark():
    quiet = _run_fixed(initial_weights(), 400, 1.0)
    strong = _run_fixed(initial_weights(), 400, 2.0)
    assert _dist_to_equilibrium(quiet) < 1e-3
    assert _dist_to_equilibrium(strong) < 1e-3
    for i in range(12):
        for j in range(12):
            assert quiet[i][j] == pytest.approx(strong[i][j], abs=1e-3)
            assert quiet[i][j] == pytest.approx(PRE[i] * POST[j], abs=1e-3)


def test_weights_stay_in_range_under_strong_spark():
    ones = [1.0] * 12
    weights = initial_weights()
    for _ in range(200):
        weights = update_weights(weights, ones, ones, DT_MAX,
                                 spark_factor=2.0)
    assert all(0.0 <= value <= 1.0 for row in weights for value in row)
    assert weights[0][0] == pytest.approx(1.0, abs=1e-3)


def test_strong_spark_converges_faster_than_quiet_spark():
    start = _dist_to_equilibrium(initial_weights())
    quiet = _run_fixed(initial_weights(), 20, 1.0)
    strong = _run_fixed(initial_weights(), 20, 2.0)
    quiet_dist = _dist_to_equilibrium(quiet)
    strong_dist = _dist_to_equilibrium(strong)
    assert 0.0 < strong_dist < quiet_dist < start
    assert strong_dist < quiet_dist * 0.7


def test_no_feed_is_the_plain_rule_exactly():
    state = [0.2] * 12
    weights = initial_weights()
    plain = recorded_transition(state, weights, "again", DT_MAX, 1)
    factored = recorded_transition(state, weights, "again", DT_MAX, 1,
                                   spark_factor=1.0)
    assert factored["weights"] == plain["weights"]
    assert factored["state12"] == plain["state12"]
    assert factored["dt_eff"] == DT_MAX
    assert factored["spark_factor"] == 1.0
    assert plain["spark_factor"] == 1.0
    doubled = recorded_transition(state, weights, "again", DT_MAX, 1,
                                  spark_factor=2.0)
    assert doubled["dt_eff"] == pytest.approx(2.0 * DT_MAX)
    assert doubled["weights"] != plain["weights"]
    assert doubled["state12"] == plain["state12"]


def test_appetite_cycle_records_the_modulated_step():
    state = A.initial_state()
    record, new_state = A.run_cycle(state, study_event=EVENT,
                                    pin={"training_steps": 50544},
                                    spark_live=_spark_state(0.5))
    assert record["spark_live"] is not None
    assert record["spark_live"]["branch_value"] == pytest.approx(0.5)
    hebb = record["hebb_spark"]
    assert hebb is not None
    assert hebb["applied"] is True
    assert hebb["source"] == "spark-live-bridge"
    assert hebb["branch_value"] == pytest.approx(0.5)
    assert hebb["amplitude"] == pytest.approx(0.5)
    assert hebb["factor"] == pytest.approx(1.5)
    assert hebb["dt"] == A.HEBB_DT
    assert hebb["dt_eff"] == pytest.approx(A.HEBB_DT * 1.5)
    assert hebb["weight_delta_norm"] > 0.0
    assert hebb["rule"] == "lived-hebb-v1"
    assert new_state["ledger"][0]["payload"]["hebb_spark"] == hebb
    assert record["chain_verified"] is True


def test_appetite_cycle_without_a_feed_is_plain_and_null():
    state = A.initial_state()
    record, new_state = A.run_cycle(state, study_event=EVENT,
                                    pin={"training_steps": 50544})
    assert record["spark_live"] is None
    assert record["hebb_spark"] is None
    plain_weights = new_state["weights"]

    state2 = A.initial_state()
    record2, new_state2 = A.run_cycle(state2, study_event=EVENT,
                                      pin={"training_steps": 50544},
                                      spark_live=_spark_state(0.0))
    assert record2["hebb_spark"] is not None
    assert record2["hebb_spark"]["factor"] == 1.0
    assert record2["hebb_spark"]["dt_eff"] == A.HEBB_DT
    assert new_state2["weights"] == plain_weights


def test_appetite_heartbeat_with_a_feed_takes_no_hebbian_step():
    state = A.initial_state()
    record, new_state = A.run_cycle(state, pin={"training_steps": 50544},
                                    spark_live=_spark_state(0.9))
    assert record["mode"] == "heartbeat"
    assert record["spark_live"] is not None
    assert record["hebb_spark"] is None
    assert new_state["weights"] == A.initial_state()["weights"]


def test_appetite_strong_spark_moves_weights_farther_in_one_cycle():
    state = A.initial_state()
    _, quiet_state = A.run_cycle(state, study_event=EVENT,
                                 spark_live=_spark_state(0.0))
    _, strong_state = A.run_cycle(state, study_event=EVENT,
                                  spark_live=_spark_state(1.0))

    def _norm(weights):
        return math.sqrt(sum(v * v for row in weights for v in row))

    assert _norm(strong_state["weights"]) > _norm(quiet_state["weights"])


def test_onyxx_cycle_surfaces_the_modulated_step():
    state = O.initial_state()
    record, new_state = O.run_onyxx_cycle(state, study_event=EVENT,
                                          pin={"training_steps": 50544},
                                          spark_live=_spark_state(0.5))
    assert record["hebb_spark"] is not None
    assert record["hebb_spark"] == record["appetite"]["hebb_spark"]
    assert record["hebb_spark"]["factor"] == pytest.approx(1.5)
    assert record["hebb_spark"]["dt_eff"] == pytest.approx(A.HEBB_DT * 1.5)
    assert record["hebb_spark"]["weight_delta_norm"] > 0.0
    assert record["chain_verified"] is True
    assert new_state["tick"] == 1


def test_onyxx_cycle_without_a_feed_records_null_honestly():
    state = O.initial_state()
    record, _ = O.run_onyxx_cycle(state, study_event=EVENT,
                                  pin={"training_steps": 50544})
    assert record["hebb_spark"] is None
    assert record["appetite"]["hebb_spark"] is None
    assert record["appetite"]["spark_live"] is None
