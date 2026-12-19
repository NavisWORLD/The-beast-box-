"""Tests for the opt-in balanced Prime-Spectral/HER54 experiment."""
import numpy as np
import pytest

from world.prime_spectral_variants import (
    PRIME_BASIS,
    arithmetic_derivative,
    build_prime_spectral,
    gaussian_kernel,
    hebbian_step,
    multiply_jets,
    prime_power_jet,
    therium_operator,
)


def test_arithmetic_derivative_leibniz_for_basis_composites():
    samples = [2, 3, 5, 7, 11, 13, 4, 6, 10, 15, 21, 26, 30, 2 * 3 * 5 * 7]
    for a in samples:
        for b in samples:
            assert arithmetic_derivative(a * b) == (
                a * arithmetic_derivative(b) + b * arithmetic_derivative(a)
            )


def test_arithmetic_derivative_uses_exact_integer_arithmetic_for_large_values():
    a = (2 ** 50) * (13 ** 30)
    b = (3 ** 45) * (11 ** 20)
    assert arithmetic_derivative(a * b) == (
        a * arithmetic_derivative(b) + b * arithmetic_derivative(a)
    )


def test_arithmetic_derivative_zero_one_and_unknown_prime():
    assert arithmetic_derivative(0) == 0
    assert arithmetic_derivative(1) == 0
    with pytest.raises(ValueError):
        arithmetic_derivative(17)


def test_prime_power_jets_and_dual_number_associativity():
    for prime in PRIME_BASIS:
        for exponent in range(5):
            value, derivative = prime_power_jet(prime, exponent)
            assert value == prime ** exponent
            assert derivative == (0 if exponent == 0 else exponent * prime ** (exponent - 1))
    a, b, c = (2.0, 1.0), (3.0, 1.0), (5.0, 1.0)
    assert multiply_jets(multiply_jets(a, b), c) == multiply_jets(a, multiply_jets(b, c))


def test_raw_and_balanced_prime_spectral_shapes_and_norms():
    result = build_prime_spectral([4, 4, 4, 4, 4, 4], t=0.37)
    assert result["raw_shape"] == (54,)
    assert result["balanced_shape"] == (54,)
    assert result["arithmetic_raw"].shape == (12,)
    assert result["harmonic_raw"].shape == (42,)
    assert np.isfinite(result["raw"]).all()
    assert np.isfinite(result["balanced"]).all()
    assert np.isclose(np.linalg.norm(result["arithmetic_balanced"]), 1.0)
    assert np.isclose(np.linalg.norm(result["harmonic_balanced"]), 1.0)


def test_raw_features_remain_distinct_from_balanced_variant():
    result = build_prime_spectral([4, 4, 4, 4, 4, 4], t=0.37)
    assert not np.allclose(result["raw"], result["balanced"])
    assert result["raw"][0] == 16.0
    assert result["raw"][1] == 32.0


def test_normalized_kernel_is_separate_and_finite():
    states = np.array([[0.0] * 54, [0.2] * 54, [-0.2] * 54])
    original = gaussian_kernel(states, sigma=0.5)
    normalized = gaussian_kernel(states, sigma=0.5, dimension_normalized=True)
    assert original.shape == normalized.shape == (3, 3)
    assert np.isfinite(original).all() and np.isfinite(normalized).all()
    assert np.allclose(np.diag(original), 1.0)
    assert np.allclose(np.diag(normalized), 1.0)
    assert normalized[0, 1] > original[0, 1]


def test_therium_operator_obeys_componentwise_beta_bound():
    x = np.zeros(54)
    p = np.ones(54)
    weight = np.eye(54) * 3.0
    output = therium_operator(x, p, 0.8, weight, beta=0.1)
    assert output.shape == (54,)
    assert np.max(np.abs(output)) <= 0.1 + 1e-12
    assert np.allclose(therium_operator(x, p, 0.0, weight, beta=0.1), 0.0)


def test_hebbian_update_reports_effective_rate_and_bounds_weights():
    weight = np.zeros((12, 12))
    pre = np.full(12, 0.5)
    post = np.full(12, 0.4)
    updated, effective_rate, delta_norm = hebbian_step(weight, pre, post, 0.1, 0.5)
    assert effective_rate == pytest.approx(0.15)
    assert np.all((updated >= 0.0) & (updated <= 1.0))
    assert delta_norm > 0.0
