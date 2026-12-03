import pytest

from scripts.zeref_growth_quality import compare_nll


def pair(a, b):
    return {"set_a_nll": a, "set_b_nll": b}


def test_improved_when_both_sets_non_regress_and_one_improves():
    result = compare_nll(pair(6.0, 5.8), pair(5.9, 5.8))
    assert result["status"] == "improved"
    assert result["non_regression"] is True
    assert result["promotion_eligible"] is False


def test_regressed_when_both_sets_worsen():
    result = compare_nll(pair(6.0, 5.8), pair(6.01, 5.81))
    assert result["status"] == "regressed"
    assert result["non_regression"] is False


def test_mixed_when_one_set_improves_and_the_other_regresses():
    result = compare_nll(pair(6.0, 5.8), pair(5.9, 5.81))
    assert result["status"] == "mixed"
    assert result["non_regression"] is False


def test_flat_within_tolerance():
    result = compare_nll(pair(6.0, 5.8), pair(6.0 + 1e-10, 5.8))
    assert result["status"] == "flat"
    assert result["non_regression"] is True


def test_rejects_non_finite_values():
    with pytest.raises(ValueError):
        compare_nll(pair(6.0, 5.8), pair(float("nan"), 5.8))
