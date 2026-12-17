from collections import Counter
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_growth_governance import (
    build_data_card,
    canonical_sha256,
    count_parameters,
    exposure_histogram,
    sample_capped_batch,
    trust_tier,
)


class Parameter:
    def __init__(self, shape):
        self.shape = shape


class Model:
    def parameters(self):
        return iter([Parameter((2, 3)), Parameter((4,))])


class Generator:
    def __init__(self):
        self.seed = 0

    def randperm(self, size):
        class Result:
            def __init__(self, values):
                self.values = values

            def tolist(self):
                return self.values
        values = list(range(size))
        shift = self.seed % max(1, size)
        self.seed += 1
        return Result(values[shift:] + values[:shift])


def rows(count=8):
    return [
        {
            "kind": "reading" if i % 2 else "chat",
            "source": f"source-{i % 4}",
            "row_sha256": f"{i:064x}",
        }
        for i in range(count)
    ]


def test_parameter_count_comes_from_tensor_shapes():
    assert count_parameters(Model()) == 10


@pytest.mark.parametrize(
    ("kind", "tier"),
    [
        ("chat", "T0"),
        ("home-lesson", "T0"),
        ("reading", "T1"),
        ("self-study", "T1"),
        ("guest-tutor", "T2"),
        ("zeref-generated", "T3"),
        ("world-now", "T4"),
        ("simulated-sensor", "T4"),
    ],
)
def test_trust_tiers_are_explicit(kind, tier):
    assert trust_tier({"kind": kind}) == tier


def test_unknown_tier_fails_closed():
    with pytest.raises(ValueError, match="unknown training row kind"):
        trust_tier({"kind": "mystery"})


def test_data_card_is_stable_and_counts_tiers():
    data = rows()
    card = build_data_card(data)
    assert card["row_count"] == 8
    assert card["tier_counts"] == {"T0": 4, "T1": 4}
    assert card["card_sha256"] == canonical_sha256(
        {key: value for key, value in card.items() if key != "card_sha256"}
    )


def test_data_card_rejects_missing_provenance_hash():
    with pytest.raises(ValueError, match="SHA-256"):
        build_data_card([{"kind": "chat", "source": "owner", "row_sha256": "bad"}])


def test_mixer_never_exposes_a_row_more_than_twice():
    pool = rows()
    exposures, sources, shelves = Counter(), Counter(), Counter()
    generator = Generator()
    log = []
    for _ in range(2):
        batch = sample_capped_batch(
            pool, exposures, sources, shelves, generator,
            batch_size=4, target_exposures=8,
            source_share_cap=1.0, shelf_share_cap=1.0,
        )
        log.extend(batch)
    receipt = exposure_histogram(log)
    assert receipt["within_row_cap"] is True
    assert receipt["max_row_exposure"] == 2


def test_mixer_fails_closed_when_row_cap_would_be_exceeded():
    pool = rows(4)
    exposures, sources, shelves = Counter(), Counter(), Counter()
    generator = Generator()
    sample_capped_batch(
        pool, exposures, sources, shelves, generator,
        batch_size=4, target_exposures=8,
        source_share_cap=1.0, shelf_share_cap=1.0,
    )
    sample_capped_batch(
        pool, exposures, sources, shelves, generator,
        batch_size=4, target_exposures=8,
        source_share_cap=1.0, shelf_share_cap=1.0,
    )
    with pytest.raises(ValueError, match="cannot fill batch"):
        sample_capped_batch(
            pool, exposures, sources, shelves, generator,
            batch_size=1, target_exposures=8,
            source_share_cap=1.0, shelf_share_cap=1.0,
        )
