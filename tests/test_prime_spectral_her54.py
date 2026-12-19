"""Regression tests for the additive prime-spectral HER54 layer."""
import numpy as np
import pytest

from world.her54_oscillator import HER54Engine
from world.prime_spectral import (
    FEATURE_SCHEMA,
    PRIME_BASIS,
    arithmetic_prime_power_derivative,
    drive_her54,
    encode_prime_power,
    multiply_first_order_jets,
)


@pytest.mark.parametrize("prime", PRIME_BASIS)
@pytest.mark.parametrize("exponent", (1, 2, 3, 4))
def test_prime_power_arithmetic_derivative(prime, exponent):
    assert arithmetic_prime_power_derivative(prime, exponent) == (
        exponent * prime ** (exponent - 1)
    )


def test_first_order_jet_product_rule():
    value, derivative = multiply_first_order_jets((3, 1), (5, 1))
    assert value == 15
    assert derivative == 8


def test_prime_power_encoder_is_54d_finite_bounded_and_distinct():
    encoded = [
        encode_prime_power(prime, exponent)
        for prime in PRIME_BASIS
        for exponent in (1, 2, 3, 4)
    ]
    assert all(vector.shape == (54,) for vector in encoded)
    assert all(np.isfinite(vector).all() for vector in encoded)
    assert all(np.max(np.abs(vector)) <= 1.0 for vector in encoded)
    assert len({vector.tobytes() for vector in encoded}) == 24


def test_encoder_rejects_nonprime_and_invalid_exponents():
    with pytest.raises(ValueError):
        encode_prime_power(4, 2)
    with pytest.raises(ValueError):
        encode_prime_power(3, 0)
    with pytest.raises(ValueError):
        encode_prime_power(17, 2)


def test_prime_spectral_layer_drives_existing_her54_without_replacing_it():
    engine = HER54Engine(seed=23, noise_sigma=0.0)
    engine.burn_in(steps=2000)
    before_steps = engine.steps
    before_state = engine.snapshot().condition54.copy()

    receipt = drive_her54(engine, 3, 2)

    assert receipt["schema"] == FEATURE_SCHEMA
    assert receipt["integer"] == 9
    assert receipt["arithmetic_derivative"] == 6
    assert receipt["her54_steps"] == before_steps + 1
    assert receipt["execution_mode"] == "local-numerical-simulation"
    assert receipt["simulated"] is True
    assert receipt["physical_hardware_execution"] is False
    assert len(receipt["feature_vector"]) == 54
    assert len(receipt["her54_output_condition54"]) == 54
    assert np.isfinite(receipt["her54_output_condition54"]).all()
    assert not np.array_equal(before_state, receipt["her54_output_condition54"])


def test_prime_spectral_her54_drive_is_reproducible():
    outputs = []
    for _ in range(2):
        engine = HER54Engine(seed=41, noise_sigma=0.0)
        engine.burn_in(steps=2000)
        outputs.append(drive_her54(engine, 5, 3)["her54_output_condition54"])
    assert np.allclose(outputs[0], outputs[1], rtol=0.0, atol=0.0)
