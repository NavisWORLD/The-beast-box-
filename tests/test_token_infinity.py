import json

import pytest

from beastbox.token_infinity import TokenInfinityStore


def test_repeat_2_to_60_uses_61_nodes_and_random_access():
    store = TokenInfinityStore()
    leaf = store.add_bytes(b"Z")
    root = store.repeat(leaf, 2**60)
    assert store.node_count == 61
    assert store.length(root) == 2**60
    assert store.byte_at(root, 0) == ord("Z")
    assert store.byte_at(root, 10**17) == ord("Z")
    assert store.byte_at(root, 2**60 - 1) == ord("Z")
    assert store.read_range(root, 2**60 - 8, 2**60) == b"Z" * 8
    assert store.verify()


def test_hash_consing_reuses_identical_leaves_and_pairs():
    store = TokenInfinityStore()
    a = store.add_bytes(b"ab")
    b = store.add_bytes(b"ab")
    assert a == b
    ab = store.concat(a, a)
    assert store.concat(b, b) == ab
    assert store.node_count == 2


def test_mixed_sequence_ranges_match_reference():
    store = TokenInfinityStore()
    parts = [store.add_bytes(x) for x in (b"alpha", b"/", b"beta", b"/", b"gamma")]
    root = parts[0]
    for part in parts[1:]:
        root = store.concat(root, part)
    expected = b"alpha/beta/gamma"
    assert store.read_range(root) == expected
    for start in range(len(expected)):
        for end in range(start, len(expected) + 1):
            assert store.read_range(root, start, end) == expected[start:end]


def test_empty_and_zero_repeat():
    store = TokenInfinityStore()
    empty = store.repeat(store.add_bytes(b"x"), 0)
    assert store.length(empty) == 0
    assert store.read_range(empty) == b""


def test_range_and_output_limits():
    store = TokenInfinityStore()
    root = store.add_bytes(b"abcdef")
    with pytest.raises(ValueError):
        store.read_range(root, 0, 6, max_output_bytes=5)
    with pytest.raises(ValueError):
        store.read_range(root, 5, 2)


def test_import_roundtrip_and_metadata():
    store = TokenInfinityStore()
    root = store.repeat(store.add_bytes(b"hello"), 16)
    payload = store.export_json([root], metadata={"layer": "diary", "step": 42})
    restored, roots, metadata = TokenInfinityStore.from_json(payload)
    assert roots == [root]
    assert metadata == {"layer": "diary", "step": 42}
    assert restored.read_range(root, 0, 80) == b"hello" * 16
    assert restored.verify()


def test_import_rejects_forward_refs_and_tampering():
    store = TokenInfinityStore()
    leaf = store.add_bytes(b"a")
    root = store.concat(leaf, leaf)
    envelope = json.loads(store.export_json([root]))
    concat_record = next(item for item in envelope["nodes"] if item["kind"] == "concat")
    concat_record["left"] = "f" * 64
    with pytest.raises(ValueError):
        TokenInfinityStore.from_json(json.dumps(envelope))


def test_node_and_depth_quotas():
    store = TokenInfinityStore(max_nodes=2, max_depth=2)
    leaf = store.add_bytes(b"a")
    parent = store.concat(leaf, leaf)
    with pytest.raises(ValueError):
        store.concat(parent, parent)
    with pytest.raises(ValueError):
        store.add_bytes(b"b")


def test_rejects_invalid_inputs():
    store = TokenInfinityStore()
    leaf = store.add_bytes(b"a")
    with pytest.raises(ValueError):
        store.repeat(leaf, -1)
    with pytest.raises(IndexError):
        store.byte_at(leaf, 1)
    with pytest.raises(ValueError):
        TokenInfinityStore.from_json("{}")



def test_content_identity_is_independent_of_fold_shape():
    store = TokenInfinityStore()
    a, b, c, d = [store.add_bytes(x) for x in (b"ab", b"cd", b"ef", b"gh")]
    left_fold = store.concat(store.concat(store.concat(a, b), c), d)
    balanced = store.concat(store.concat(a, b), store.concat(c, d))
    assert left_fold != balanced
    assert store.content_sha256(left_fold) == store.content_sha256(balanced)
    assert store.read_range(left_fold) == store.read_range(balanced)


def test_balanced_root_has_logarithmic_depth():
    store = TokenInfinityStore()
    parts = [store.add_bytes(bytes([i % 256])) for i in range(128)]
    root = store.balanced_root(parts)
    assert store.length(root) == 128
    assert store._require(root).depth <= 8
    assert store.read_range(root) == bytes(i % 256 for i in range(128))


def test_content_hash_has_expansion_quota():
    store = TokenInfinityStore()
    root = store.repeat(store.add_bytes(b"x"), 1024)
    with pytest.raises(ValueError):
        store.content_sha256(root, max_bytes=1023)
