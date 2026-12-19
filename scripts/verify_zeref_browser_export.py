#!/usr/bin/env python3
"""Verify the published browser export files against their manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def _file_sha256(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            digest.update(block)
    return size, digest.hexdigest()


def verify_export(root: Path) -> dict[str, Any]:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    onnx = manifest["onnx"]
    chunks = onnx["chunks"]
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("ONNX chunk list is empty")

    whole_digest = hashlib.sha256()
    whole_size = 0
    for chunk in chunks:
        name = chunk["file"]
        if not isinstance(name, str) or Path(name).name != name:
            raise ValueError("ONNX chunk filename is invalid")
        path = root / name
        size, digest = _file_sha256(path)
        if size >= 50_000_000:
            raise ValueError("ONNX chunk exceeds the artifact size limit: " + name)
        if size != chunk["bytes"] or digest != chunk["sha256"]:
            raise ValueError("ONNX chunk hash or size mismatch: " + name)
        whole_size += size
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                whole_digest.update(block)

    if whole_size != onnx["bytes"] or whole_digest.hexdigest() != onnx["sha256"]:
        raise ValueError("ONNX aggregate hash or size mismatch")

    tokenizer = manifest["tokenizer"]
    tokenizer_name = tokenizer["file"]
    if not isinstance(tokenizer_name, str) or Path(tokenizer_name).name != tokenizer_name:
        raise ValueError("tokenizer filename is invalid")
    if _file_sha256(root / tokenizer_name)[1] != tokenizer["sha256"]:
        raise ValueError("tokenizer hash mismatch")

    checkpoint_sha = manifest["provenance"]["checkpoint_sha256"]
    reference = json.loads(
        (root / "parity-reference.json").read_text(encoding="utf-8")
    )
    greedy = reference.get("greedy")
    if (
        reference.get("checkpoint_sha256") != checkpoint_sha
        or not isinstance(greedy, list)
        or len(greedy) != 9
        or not all(
            isinstance(row, dict) and row.get("onnx_python_ids_equal") is True
            for row in greedy
        )
        or manifest["parity"]["onnxruntime_python_vs_torch_greedy"] != "9/9"
    ):
        raise ValueError("ONNX parity evidence does not match the pinned checkpoint")

    return {
        "onnx_sha256": onnx["sha256"],
        "bytes": whole_size,
        "chunks": len(chunks),
        "checkpoint_sha256": checkpoint_sha,
        "parity": "9/9",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export_dir", type=Path)
    args = parser.parse_args(argv)
    result = verify_export(args.export_dir)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
