"""Lossless recursive byte composition for effectively unbounded symbolic sequences.

This codec is an auxiliary representation layer. Its dynamically created symbols
are not RAWRPHOS embedding IDs and must never be passed to the pinned model.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

SCHEMA = "rawrphos-recursive-byte-composition/v1"
BYTE_SYMBOLS = 256
DEFAULT_MAX_RULES = 4096
DEFAULT_MAX_OUTPUT_BYTES = 16 * 1024 * 1024


class RecursiveByteCodec:
    """Deterministic byte-pair grammar codec with bounded, exact decompression."""

    @staticmethod
    def encode(
        value: str | bytes,
        *,
        min_pair_frequency: int = 2,
        max_rules: int = DEFAULT_MAX_RULES,
    ) -> dict[str, Any]:
        if isinstance(value, str):
            raw = value.encode("utf-8", errors="strict")
            is_text = True
        elif isinstance(value, bytes):
            raw = value
            is_text = False
        else:
            raise TypeError("value must be str or bytes")
        if type(min_pair_frequency) is not int or min_pair_frequency < 2:
            raise ValueError("min_pair_frequency must be an integer >= 2")
        if type(max_rules) is not int or not 0 <= max_rules <= 100_000:
            raise ValueError("max_rules must be an integer between 0 and 100000")

        symbols = list(raw)
        rules: list[list[int]] = []
        for _ in range(max_rules):
            counts: Counter[tuple[int, int]] = Counter()
            index = 0
            while index + 1 < len(symbols):
                pair = (symbols[index], symbols[index + 1])
                counts[pair] += 1
                index += 2
            if not counts:
                break
            pair, frequency = min(counts.items(), key=lambda item: (-item[1], item[0]))
            if frequency < min_pair_frequency:
                break

            new_symbol = BYTE_SYMBOLS + len(rules)
            rules.append([pair[0], pair[1]])
            merged: list[int] = []
            index = 0
            while index < len(symbols):
                if index + 1 < len(symbols) and (symbols[index], symbols[index + 1]) == pair:
                    merged.append(new_symbol)
                    index += 2
                else:
                    merged.append(symbols[index])
                    index += 1
            symbols = merged

        return {
            "schema": SCHEMA,
            "text": is_text,
            "original_length": len(raw),
            "rules": rules,
            "symbols": symbols,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    @staticmethod
    def decode(
        packet: dict[str, Any],
        *,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
        max_rules: int = DEFAULT_MAX_RULES,
    ) -> bytes:
        if not isinstance(packet, dict) or packet.get("schema") != SCHEMA:
            raise ValueError("unsupported recursive-composition packet")
        if type(max_output_bytes) is not int or max_output_bytes < 0:
            raise ValueError("max_output_bytes must be a non-negative integer")
        rules = packet.get("rules")
        symbols = packet.get("symbols")
        original_length = packet.get("original_length")
        if type(max_rules) is not int or max_rules < 0:
            raise ValueError("max_rules must be a non-negative integer")
        if not isinstance(rules, list) or len(rules) > max_rules:
            raise ValueError("invalid or excessive composition rules")
        if not isinstance(symbols, list):
            raise ValueError("invalid symbol stream")
        if type(original_length) is not int or not 0 <= original_length <= max_output_bytes:
            raise ValueError("declared output length exceeds limit")

        lengths = [1] * BYTE_SYMBOLS
        for offset, rule in enumerate(rules):
            new_symbol = BYTE_SYMBOLS + offset
            if (
                not isinstance(rule, list)
                or len(rule) != 2
                or any(type(child) is not int or child < 0 or child >= new_symbol for child in rule)
            ):
                raise ValueError("composition rules must reference earlier symbols only")
            expanded_length = lengths[rule[0]] + lengths[rule[1]]
            if expanded_length > max_output_bytes:
                raise ValueError("composition rule exceeds decompression limit")
            lengths.append(expanded_length)

        total = 0
        for symbol in symbols:
            if type(symbol) is not int or not 0 <= symbol < len(lengths):
                raise ValueError("invalid symbol reference")
            total += lengths[symbol]
            if total > max_output_bytes:
                raise ValueError("decompressed output exceeds limit")
        if total != original_length:
            raise ValueError("decompressed length does not match packet")

        output = bytearray()
        stack: list[int] = []
        for symbol in symbols:
            stack.append(symbol)
            while stack:
                current = stack.pop()
                if current < BYTE_SYMBOLS:
                    output.append(current)
                else:
                    left, right = rules[current - BYTE_SYMBOLS]
                    stack.append(right)
                    stack.append(left)

        raw = bytes(output)
        if hashlib.sha256(raw).hexdigest() != packet.get("sha256"):
            raise ValueError("decompressed content hash mismatch")
        return raw

    @staticmethod
    def decode_text(
        packet: dict[str, Any],
        *,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
        max_rules: int = DEFAULT_MAX_RULES,
    ) -> str:
        if not isinstance(packet, dict) or packet.get("text") is not True:
            raise ValueError("packet does not declare UTF-8 text")
        return RecursiveByteCodec.decode(
            packet, max_output_bytes=max_output_bytes, max_rules=max_rules
        ).decode("utf-8", errors="strict")
