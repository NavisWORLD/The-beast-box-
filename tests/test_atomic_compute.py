import pytest

from beastbox.atomic_compute import AtomicWeightGenerator, LayerSpec


def test_indexed_weight_is_repeatable_and_seeded():
    spec = LayerSpec("attention.q", 54, 54, bits=8)
    first = AtomicWeightGenerator("beast-seed")
    second = AtomicWeightGenerator("beast-seed")
    other = AtomicWeightGenerator("different-seed")
    assert first.weight_at(spec, 12, 37) == second.weight_at(spec, 12, 37)
    assert first.weight_at(spec, 12, 37) != other.weight_at(spec, 12, 37)


def test_random_access_does_not_allocate_declared_dense_layer():
    generator = AtomicWeightGenerator(b"fixed")
    small = LayerSpec("shared", 54, 54)
    huge = LayerSpec("shared", 1_000_000, 1_000_000)
    assert generator.weight_at(small, 53, 53) == generator.weight_at(huge, 53, 53)


def test_index_bounds_and_invalid_seed():
    with pytest.raises(ValueError):
        AtomicWeightGenerator(b"")
    with pytest.raises(IndexError):
        AtomicWeightGenerator("x").weight_at(LayerSpec("x", 2, 2), 2, 0)


@pytest.mark.parametrize("bits", [1, 2, 4, 8, 16])
def test_supported_quantization_stays_within_scale(bits):
    spec = LayerSpec("mlp", 8, 8, scale=0.75, bits=bits)
    generator = AtomicWeightGenerator("quantized")
    values = [generator.weight_at(spec, r, c) for r in range(8) for c in range(8)]
    assert all(-0.75 <= value <= 0.75 for value in values)
    if bits == 1:
        assert set(values) <= {-0.75, 0.75}


def test_chunk_streaming_covers_exact_flat_range_without_dense_api():
    generator = AtomicWeightGenerator("stream")
    spec = LayerSpec("layer", 7, 9, bits=4)
    chunks = list(generator.iter_chunks(spec, chunk_weights=11, start=5, stop=51))
    assert [start for start, _ in chunks] == [5, 16, 27, 38, 49]
    flattened = [value for _, chunk in chunks for value in chunk]
    expected = [
        generator.weight_at(spec, index // spec.columns, index % spec.columns)
        for index in range(5, 51)
    ]
    assert flattened == expected
    assert max(len(chunk) for _, chunk in chunks) <= 11


def test_stream_range_validation():
    generator = AtomicWeightGenerator("stream")
    spec = LayerSpec("layer", 2, 2)
    with pytest.raises(ValueError):
        list(generator.iter_chunks(spec, chunk_weights=0))
    with pytest.raises(ValueError):
        list(generator.iter_chunks(spec, start=3, stop=5))


def test_manifest_is_versioned_and_does_not_expose_seed():
    generator = AtomicWeightGenerator("private-seed")
    manifest = generator.manifest((LayerSpec("a", 4, 4, bits=4),))
    assert manifest["schema"] == "beastbox-atomic-weights/v1"
    assert manifest["layers"][0]["weight_count"] == 16
    assert "private-seed" not in repr(manifest)


def test_duplicate_layer_names_rejected():
    generator = AtomicWeightGenerator("seed")
    spec = LayerSpec("same", 2, 2)
    with pytest.raises(ValueError):
        generator.manifest((spec, spec))
