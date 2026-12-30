"""Fresh greedy token replay against the pinned Pages parity reference."""

import json
import sys
from pathlib import Path

import torch
from rawrphos.architecture.generation import generate
from rawrphos.inference.engine import Engine

from scripts.zeref_gate129 import PIN, check, save, sha


@torch.no_grad()
def verify(path, folder, out):
    e = Engine(path, max_new_tokens=64, threads=1, expected_sha256=PIN)
    ref = folder / "parity-reference.json"
    manifest = folder / "manifest.json"
    m = json.loads(manifest.read_text())
    data = json.loads(ref.read_text())
    check(
        data["checkpoint_sha256"] == m["provenance"]["checkpoint_sha256"] == PIN
        and len(data["greedy"]) == 9,
        "reference pin",
    )
    rows = []
    for r in data["greedy"]:
        ids = r["prompt_ids"]
        actual = [
            i
            for i, _ in generate(
                e.model,
                torch.tensor([ids]),
                max_new_tokens=64,
                temperature=0,
                top_k=40,
                eos_token_id=e.tokenizer.eos_id,
                repetition_penalty=e.REPETITION_PENALTY,
                no_repeat_ngram=e.NO_REPEAT_NGRAM,
            )
        ]
        rows.append(
            [
                r["text"],
                ids,
                r["torch_ids"],
                actual,
                r["onnx_python_ids_equal"],
                r["reply"],
                e.tokenizer.decode(actual),
            ]
        )
    save(
        out / "parity.json",
        dict(
            reference=sha(ref.read_bytes()),
            manifest=sha(manifest.read_bytes()),
            checkpoint=PIN,
            rows=rows,
        ),
    )


if __name__ == "__main__":
    verify(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
