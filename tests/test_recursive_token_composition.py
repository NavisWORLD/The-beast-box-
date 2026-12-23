from __future__ import annotations

import copy

import pytest

from models.rawrphos.tokenizer.recursive_codec import RecursiveByteCodec


def test_recursive_composition_roundtrips_unicode_and_repeated_patterns():
    text = ("RAWRPHØS 🌌 | こんにちは | cosmic-synapse\n" * 80) + "🧬"
    packet = RecursiveByteCodec.encode(text)
    assert RecursiveByteCodec.decode_text(packet) == text
    assert len(packet["symbols"]) < packet["original_length"]
    assert packet["rules"]


def test_recursive_composition_is_deterministic():
    sample = "abcabcabcabcabcabc" * 10
    assert RecursiveByteCodec.encode(sample) == RecursiveByteCodec.encode(sample)


def test_empty_and_arbitrary_binary_roundtrip():
    empty = RecursiveByteCodec.encode("")
    binary = bytes(range(256)) * 3
    assert RecursiveByteCodec.decode_text(empty) == ""
    assert RecursiveByteCodec.decode(RecursiveByteCodec.encode(binary)) == binary


def test_decompression_rejects_output_bombs_before_expansion():
    packet = RecursiveByteCodec.encode("A" * 4096, max_rules=32)
    with pytest.raises(ValueError, match="limit"):
        RecursiveByteCodec.decode(packet, max_output_bytes=128)


def test_decompression_rejects_forward_references_and_hash_tampering():
    packet = RecursiveByteCodec.encode("abababab")
    broken = copy.deepcopy(packet)
    broken["rules"][0] = [256, 97]
    with pytest.raises(ValueError, match="earlier"):
        RecursiveByteCodec.decode(broken)

    broken = copy.deepcopy(packet)
    broken["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="hash"):
        RecursiveByteCodec.decode(broken)


def test_text_decoder_rejects_binary_packet():
    packet = RecursiveByteCodec.encode(bytes([255]))
    with pytest.raises(ValueError, match="UTF-8 text"):
        RecursiveByteCodec.decode_text(packet)


def test_decompression_rejects_invalid_limits_and_packet_types():
    packet = RecursiveByteCodec.encode("safe")
    with pytest.raises(ValueError, match="max_rules"):
        RecursiveByteCodec.decode(packet, max_rules=-1)
    with pytest.raises(ValueError, match="UTF-8 text"):
        RecursiveByteCodec.decode_text([])
