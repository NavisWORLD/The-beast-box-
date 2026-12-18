"""Content-addressed recursive sequence DAG with bounded lazy reads.

This is a storage/representation layer, not a neural tokenizer. Dynamic node IDs
must never be passed to RAWRPHOS embeddings. Expand only bounded ranges into the
existing model tokenizer when inference explicitly requests them.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Iterable, Iterator

SCHEMA = "beastbox-token-infinity-dag/v1"
DEFAULT_MAX_NODES = 1_000_000
DEFAULT_MAX_DEPTH = 4096
DEFAULT_MAX_READ_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Node:
    node_id: str
    kind: str
    length: int
    depth: int
    data: bytes | None = None
    left: str | None = None
    right: str | None = None


class TokenInfinityStore:
    """Immutable, hash-consed DAG for byte sequences and recursive composition."""

    def __init__(self, *, max_nodes: int = DEFAULT_MAX_NODES, max_depth: int = DEFAULT_MAX_DEPTH) -> None:
        if type(max_nodes) is not int or max_nodes < 1:
            raise ValueError("max_nodes must be a positive integer")
        if type(max_depth) is not int or max_depth < 1:
            raise ValueError("max_depth must be a positive integer")
        self.max_nodes = max_nodes
        self.max_depth = max_depth
        self._nodes: dict[str, Node] = {}

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    def _insert(self, node: Node) -> str:
        existing = self._nodes.get(node.node_id)
        if existing is not None:
            if existing != node:
                raise ValueError("content-address collision")
            return node.node_id
        if len(self._nodes) >= self.max_nodes:
            raise ValueError("node quota exceeded")
        if node.depth > self.max_depth:
            raise ValueError("composition depth quota exceeded")
        self._nodes[node.node_id] = node
        return node.node_id

    def add_bytes(self, value: bytes | bytearray | memoryview) -> str:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise TypeError("value must be bytes-like")
        data = bytes(value)
        material = b"BBTI:LEAF:v1\\0" + len(data).to_bytes(8, "big") + data
        digest = hashlib.sha256(material).hexdigest()
        return self._insert(Node(digest, "leaf", len(data), 1, data=data))

    def concat(self, left: str, right: str) -> str:
        a = self._require(left)
        b = self._require(right)
        length = a.length + b.length
        depth = max(a.depth, b.depth) + 1
        material = (
            b"BBTI:CONCAT:v1\\0" + bytes.fromhex(left) + bytes.fromhex(right)
            + str(a.length).encode("ascii") + b":" + str(b.length).encode("ascii")
        )
        digest = hashlib.sha256(material).hexdigest()
        return self._insert(Node(digest, "concat", length, depth, left=left, right=right))

    def repeat(self, node_id: str, times: int) -> str:
        """Build a shared doubling DAG in O(log(times)) new nodes."""
        if type(times) is not int or times < 0:
            raise ValueError("times must be a non-negative integer")
        self._require(node_id)
        if times == 0:
            return self.add_bytes(b"")
        result: str | None = None
        power = node_id
        count = times
        while count:
            if count & 1:
                result = power if result is None else self.concat(result, power)
            count >>= 1
            if count:
                power = self.concat(power, power)
        assert result is not None
        return result

    def _require(self, node_id: str) -> Node:
        if not isinstance(node_id, str) or len(node_id) != 64:
            raise ValueError("invalid node reference")
        try:
            node = self._nodes[node_id]
        except KeyError as exc:
            raise ValueError("unknown node reference") from exc
        return node

    def length(self, node_id: str) -> int:
        return self._require(node_id).length

    def byte_at(self, node_id: str, index: int) -> int:
        node = self._require(node_id)
        if type(index) is not int or index < 0 or index >= node.length:
            raise IndexError("byte index out of range")
        while node.kind == "concat":
            assert node.left is not None and node.right is not None
            left = self._require(node.left)
            if index < left.length:
                node = left
            else:
                index -= left.length
                node = self._require(node.right)
        assert node.data is not None
        return node.data[index]

    def iter_range(
        self,
        node_id: str,
        start: int = 0,
        end: int | None = None,
        *,
        max_output_bytes: int = DEFAULT_MAX_READ_BYTES,
    ) -> Iterator[bytes]:
        root = self._require(node_id)
        if end is None:
            end = root.length
        if type(start) is not int or type(end) is not int or start < 0 or end < start or end > root.length:
            raise ValueError("invalid range")
        if type(max_output_bytes) is not int or max_output_bytes < 0 or end - start > max_output_bytes:
            raise ValueError("requested range exceeds output limit")
        stack: list[tuple[str, int, int]] = [(node_id, start, end)]
        while stack:
            current_id, lo, hi = stack.pop()
            if lo >= hi:
                continue
            current = self._require(current_id)
            if current.kind == "leaf":
                assert current.data is not None
                yield current.data[lo:hi]
                continue
            assert current.left is not None and current.right is not None
            left = self._require(current.left)
            split = left.length
            if hi > split:
                stack.append((current.right, max(0, lo - split), hi - split))
            if lo < split:
                stack.append((current.left, lo, min(hi, split)))

    def read_range(
        self,
        node_id: str,
        start: int = 0,
        end: int | None = None,
        *,
        max_output_bytes: int = DEFAULT_MAX_READ_BYTES,
    ) -> bytes:
        return b"".join(self.iter_range(node_id, start, end, max_output_bytes=max_output_bytes))

    def content_sha256(
        self,
        node_id: str,
        *,
        max_bytes: int = DEFAULT_MAX_READ_BYTES,
        chunk_bytes: int = 1024 * 1024,
    ) -> str:
        """Return the canonical SHA-256 of expanded bytes, independent of DAG shape.

        This necessarily reads the complete represented sequence. The byte quota
        prevents a compact DAG from causing an unbounded hashing operation.
        """
        root = self._require(node_id)
        if type(max_bytes) is not int or max_bytes < 0 or root.length > max_bytes:
            raise ValueError("content hashing exceeds byte limit")
        if type(chunk_bytes) is not int or chunk_bytes < 1:
            raise ValueError("chunk_bytes must be a positive integer")
        digest = hashlib.sha256()
        for chunk in self.iter_range(node_id, max_output_bytes=max_bytes):
            for offset in range(0, len(chunk), chunk_bytes):
                digest.update(chunk[offset:offset + chunk_bytes])
        return digest.hexdigest()

    def balanced_root(self, parts: Iterable[str]) -> str:
        """Compose existing roots into a balanced tree for logarithmic-depth reads.

        Creates O(number of parts) internal nodes. It does not claim O(1) work
        for a balanced append; use concat() when constant new-node cost matters.
        """
        level = list(parts)
        if not level:
            return self.add_bytes(b"")
        for node_id in level:
            self._require(node_id)
        while len(level) > 1:
            next_level: list[str] = []
            for index in range(0, len(level), 2):
                if index + 1 == len(level):
                    next_level.append(level[index])
                else:
                    next_level.append(self.concat(level[index], level[index + 1]))
            level = next_level
        return level[0]

    def export_json(self, roots: Iterable[str], *, metadata: dict[str, Any] | None = None) -> str:
        root_ids = list(dict.fromkeys(roots))
        for root in root_ids:
            self._require(root)
        reachable: set[str] = set()
        stack = list(root_ids)
        while stack:
            node_id = stack.pop()
            if node_id in reachable:
                continue
            node = self._require(node_id)
            reachable.add(node_id)
            if node.kind == "concat":
                assert node.left is not None and node.right is not None
                stack.extend((node.left, node.right))
        records = []
        for node_id, node in self._nodes.items():
            if node_id not in reachable:
                continue
            if node.kind == "leaf":
                records.append({
                    "id": node_id,
                    "kind": "leaf",
                    "length": node.length,
                    "data_b64": base64.b64encode(node.data or b"").decode("ascii"),
                })
            else:
                records.append({
                    "id": node_id,
                    "kind": "concat",
                    "length": node.length,
                    "left": node.left,
                    "right": node.right,
                })
        envelope = {"schema": SCHEMA, "roots": root_ids, "metadata": metadata or {}, "nodes": records}
        return json.dumps(envelope, sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(
        cls,
        payload: str,
        *,
        max_nodes: int = DEFAULT_MAX_NODES,
        max_depth: int = DEFAULT_MAX_DEPTH,
    ) -> tuple["TokenInfinityStore", list[str], dict[str, Any]]:
        if not isinstance(payload, str):
            raise TypeError("payload must be text")
        try:
            envelope = json.loads(payload)
        except (ValueError, TypeError) as exc:
            raise ValueError("invalid JSON envelope") from exc
        if not isinstance(envelope, dict) or envelope.get("schema") != SCHEMA:
            raise ValueError("unsupported Token Infinity schema")
        records = envelope.get("nodes")
        roots = envelope.get("roots")
        metadata = envelope.get("metadata", {})
        if (
            not isinstance(records, list)
            or len(records) > max_nodes
            or not isinstance(roots, list)
            or not isinstance(metadata, dict)
        ):
            raise ValueError("invalid envelope structure or quota exceeded")
        store = cls(max_nodes=max_nodes, max_depth=max_depth)
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("invalid node record")
            node_id = record.get("id")
            kind = record.get("kind")
            if kind == "leaf":
                try:
                    data = base64.b64decode(record.get("data_b64", ""), validate=True)
                except (ValueError, TypeError) as exc:
                    raise ValueError("invalid leaf encoding") from exc
                actual = store.add_bytes(data)
            elif kind == "concat":
                left, right = record.get("left"), record.get("right")
                actual = store.concat(left, right)
            else:
                raise ValueError("unknown node kind")
            if actual != node_id or store.length(actual) != record.get("length"):
                raise ValueError("node integrity or length check failed")
        for root in roots:
            store._require(root)
        return store, roots, metadata

    def verify(self) -> bool:
        """Recompute every structural ID and derived length/depth invariant."""
        for node_id, node in self._nodes.items():
            if node.kind == "leaf":
                if node.data is None or node.length != len(node.data):
                    return False
                material = b"BBTI:LEAF:v1\\0" + len(node.data).to_bytes(8, "big") + node.data
                if hashlib.sha256(material).hexdigest() != node_id:
                    return False
            elif node.kind == "concat":
                if node.left not in self._nodes or node.right not in self._nodes:
                    return False
                left, right = self._nodes[node.left], self._nodes[node.right]
                material = (
                    b"BBTI:CONCAT:v1\\0" + bytes.fromhex(node.left) + bytes.fromhex(node.right)
                    + str(left.length).encode("ascii") + b":" + str(right.length).encode("ascii")
                )
                if (
                    hashlib.sha256(material).hexdigest() != node_id
                    or node.length != left.length + right.length
                    or node.depth != max(left.depth, right.depth) + 1
                ):
                    return False
            else:
                return False
        return True
