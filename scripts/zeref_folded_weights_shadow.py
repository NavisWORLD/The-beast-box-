"""CST Token Infinity on exact native weight bytes, shadow only.

Fold structure preserves bytes, not neural semantics by approximation. The
optional DEFLATE leaf transport codec is conventional, not CST mathematics.
This does not page the ONNX runtime or imply physical-device RAM savings.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from beastbox.token_infinity import TokenInfinityStore

MAGIC = b"ZCSTFW01"
HEADER = struct.Struct(">8s32sQII")
LEAF = struct.Struct(">B32sII")
BRANCH = struct.Struct(">B32s32s32sQ")
PAGE = 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024
MAX_NODES = 300_000


def stream_sha256(f):
    """Python 3.10-compatible bounded content hashing."""
    digest = hashlib.sha256()
    while block := f.read(PAGE):
        digest.update(block)
    return digest.hexdigest()


def exact(f, n):
    value = f.read(n)
    if len(value) != n:
        raise ValueError("truncated folded weight archive")
    return value


def build(raw, archive, compress):
    """Use the existing fold, recording unique leaves and exact branch pairs."""
    store = TokenInfinityStore(max_nodes=MAX_NODES)
    seen = set()
    roots = []
    repeated = 0
    with raw.open("rb") as src, archive.open("wb") as out:
        out.write(bytes(HEADER.size))
        while block := src.read(PAGE):
            node = store.add_bytes(block)
            roots.append(node)
            if node in seen:
                repeated += len(block)
                continue
            seen.add(node)
            packed = zlib.compress(block, 6) if compress else block
            flag = 1 if len(packed) < len(block) else 0
            payload = packed if flag else block
            out.write(LEAF.pack(flag, bytes.fromhex(node), len(block), len(payload)))
            out.write(payload)
        if not roots:
            raise ValueError("empty graph")
        initial = len(roots)
        while len(roots) > 1:
            level = []
            for i in range(0, len(roots), 2):
                left = roots[i]
                if i + 1 == len(roots):
                    level.append(left)
                    continue
                right = roots[i + 1]
                node = store.concat(left, right)
                if node not in seen:
                    out.write(BRANCH.pack(2, bytes.fromhex(node), bytes.fromhex(left),
                                          bytes.fromhex(right), store.length(node)))
                    seen.add(node)
                level.append(node)
            roots = level
        root = roots[0]
        out.seek(0)
        out.write(HEADER.pack(MAGIC, bytes.fromhex(root), store.length(root),
                              len(seen), PAGE))
        assert store.verify()
    return root, initial, repeated, len(seen)


def restore(archive):
    """Fail closed on corruption, output quota, invalid edges and extra data."""
    store = TokenInfinityStore(max_nodes=MAX_NODES)
    seen = set()
    with archive.open("rb") as f:
        magic, root, length, count, page = HEADER.unpack(exact(f, HEADER.size))
        if magic != MAGIC or not 0 < length <= MAX_BYTES or not 0 < count <= MAX_NODES or page != PAGE:
            raise ValueError("invalid archive header")
        leaf_total = 0
        for _ in range(count):
            tag = exact(f, 1)
            if tag == b"\x02":
                _, expected, left, right, extent = BRANCH.unpack(tag + exact(f, BRANCH.size - 1))
                node = store.concat(left.hex(), right.hex())
                if store.length(node) != extent or extent > length:
                    raise ValueError("invalid branch extent")
            elif tag in (b"\x00", b"\x01"):
                _, expected, rawlen, storedlen = LEAF.unpack(tag + exact(f, LEAF.size - 1))
                if not 0 < storedlen <= rawlen <= PAGE or leaf_total + rawlen > length:
                    raise ValueError("invalid leaf extent")
                payload = exact(f, storedlen)
                if tag == b"\x01":
                    d = zlib.decompressobj()
                    payload = d.decompress(payload, rawlen + 1)
                    if not d.eof or d.unconsumed_tail or d.unused_data:
                        raise ValueError("invalid compressed leaf")
                if len(payload) != rawlen:
                    raise ValueError("leaf size mismatch")
                node = store.add_bytes(payload)
                leaf_total += rawlen
            else:
                raise ValueError("unknown node type")
            if node != expected.hex() or node in seen:
                raise ValueError("node identity mismatch")
            seen.add(node)
        if f.read(1) or root.hex() not in seen or store.length(root.hex()) != length:
            raise ValueError("invalid archive root or extra bytes")
        if not store.verify():
            raise ValueError("invalid fold")
    return store, root.hex(), length


def materialize(archive, dest, expected_digest):
    """Shadow export: reconstruct one verified page at a time; never overwrite."""
    store, root, total = restore(archive)
    h = hashlib.sha256()
    temporary = dest.with_name(dest.name + ".partial")
    if dest.exists() or temporary.exists():
        raise ValueError("refusing to overwrite an existing graph")
    try:
        with temporary.open("xb") as out:
            for lo in range(0, total, PAGE):
                block = store.read_range(root, lo, min(total, lo + PAGE),
                                         max_output_bytes=PAGE)
                h.update(block)
                out.write(block)
        if h.hexdigest() != expected_digest:
            raise ValueError("restored graph digest mismatch")
        temporary.rename(dest)
    finally:
        if temporary.exists():
            temporary.unlink()


def run(graph, expected_digest, out):
    size = graph.stat().st_size
    if not 0 < size <= MAX_BYTES:
        raise ValueError("graph exceeds shadow quota")
    with graph.open("rb") as src:
        got = stream_sha256(src)
    if got != expected_digest:
        raise ValueError("immutable graph digest mismatch")
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for compress in (False, True):
        start = time.monotonic()
        pack = out / ("deflate.cstfold" if compress else "raw.cstfold")
        root, leaves, repeated, nodes = build(graph, pack, compress)
        store, restored_root, total = restore(pack)
        assert total == size and root == restored_root
        h = hashlib.sha256()
        for lo in range(0, size, PAGE):
            h.update(store.read_range(root, lo, min(size, lo + PAGE), max_output_bytes=PAGE))
        assert h.hexdigest() == expected_digest
        rng = random.Random(131)
        with graph.open("rb") as src:
            for _ in range(32):
                lo = rng.randrange(max(1, size - 8192))
                n = min(8192, size - lo)
                src.seek(lo)
                assert store.read_range(root, lo, lo + n, max_output_bytes=8192) == src.read(n)
        with pack.open("rb") as f:
            pack_sha = stream_sha256(f)
        result = dict(leaf_codec="DEFLATE_IF_SMALLER" if compress else "NONE",
                      source_bytes=size, archive_bytes=pack.stat().st_size,
                      archive_sha256=pack_sha, root=root, leaf_references=leaves,
                      duplicate_payload_bytes=repeated, node_count=nodes,
                      reconstructed_sha256=h.hexdigest(), exact_reconstruction=True,
                      exact_ranges=32, max_materialized_range_bytes=PAGE,
                      elapsed_seconds=time.monotonic()-start)
        results.append(result)
        print(json.dumps(result), flush=True)
        del store
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--graph", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--materialize", type=Path)
    a = p.parse_args()
    rows = run(a.graph, a.sha256, a.out)
    if a.materialize:
        materialize(a.out / "deflate.cstfold", a.materialize, a.sha256)
    (a.out / "fold-receipt.json").write_text(json.dumps({
        "schema": "zeref-cst-folded-weights-shadow/v1", "label": "DERIVED",
        "route": "shadow_not_deployed", "rows": rows,
        "scope": "exact storage and reconstruction, not inference residency or physical device proof"
    }, indent=2) + "\n")
