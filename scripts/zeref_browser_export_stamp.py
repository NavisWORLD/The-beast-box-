"""Stamp the exported pin, graph and run into the two review-facing text files.

This runs after the real exporter and before the contract/asset checks. It does
not change the model, the manifest, the publication preflight or approval gate.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path


def replace_once(pattern: str, replacement: str, text: str, label: str) -> str:
    result, count = re.subn(pattern, lambda _: replacement, text, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"{label}: found {count}; expected 1")
    return result


def stamp(root: Path, run_id: str, attempt: str) -> None:
    if not re.fullmatch(r"[1-9][0-9]*", run_id) or not re.fullmatch(r"[1-9][0-9]*", attempt):
        raise ValueError("invalid export run identity")
    evidence = root / "evidence/zeref-browser-brain-001"
    man = json.loads((evidence / "manifest.json").read_text(encoding="utf-8"))
    p, graph = man["provenance"], man["onnx"]
    steps, sha, tag = p["training_steps"], p["checkpoint_sha256"], p["release_tag"]
    graph_sha, size, chunks = graph["sha256"], graph["bytes"], graph["chunks"]
    parity = man["parity"]["onnxruntime_python_vs_torch_greedy"]
    if (type(steps) is not int or steps <= 0 or not re.fullmatch(r"[0-9a-f]{64}", sha)
            or not re.fullmatch(r"zeref-006-cycle-[0-9]+-" + sha[:12], tag)
            or not re.fullmatch(r"[0-9a-f]{64}", graph_sha)
            or type(size) is not int or size <= 0 or not isinstance(chunks, list) or not chunks
            or any(type(c.get("bytes")) is not int or not 0 < c["bytes"] < 50 * 1024**2
                   or not re.fullmatch(r"[0-9a-f]{64}", c.get("sha256", "")) for c in chunks)
            or sum(c["bytes"] for c in chunks) != size or parity != "9/9"):
        raise ValueError("invalid or unverified export manifest metadata")

    test, readme = root / "tests/test_zeref_onnx_export_contract.py", evidence / "README.md"
    t = test.read_text(encoding="utf-8")
    t = replace_once(r'p\["training_steps"\] == \d+', f'p["training_steps"] == {steps}', t, "test steps")
    t = replace_once(r'p\["checkpoint_sha256"\]\.startswith\("[0-9a-f]{12}"\)',
                     f'p["checkpoint_sha256"].startswith("{sha[:12]}")', t, "test sha")
    t = replace_once(r'p\["release_tag"\] == "zeref-006-cycle-\d+-[0-9a-f]{12}"',
                     f'p["release_tag"] == "{tag}"', t, "test tag")

    r = readme.read_text(encoding="utf-8")
    r = replace_once(r"export record \(\d{4}-\d{2}-\d{2}\)", f"export record ({date.today().isoformat()})", r, "README date")
    r = replace_once(
        r"step \d+, (?:sha256 [0-9a-f]{12}\u2026|SHA-256 `[0-9a-f]{64}`), release `?zeref-006-cycle-\d+-[0-9a-f]{12}`?",
        f"step {steps}, SHA-256 `{sha}`, release `{tag}`", r, "README source line")
    r = replace_once(r"^- Exporter: [^\r\n]+$",
                     f"- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into {len(chunks)} chunks under 50 MiB. Verified total {size:,} bytes; graph SHA-256 `{graph_sha}`.",
                     r, "README exporter line")
    r = replace_once(r"^- Python parity [^\r\n]+$",
                     f"- Python parity (ONNX Runtime CPU versus torch Engine, greedy): {parity} token for token. Exported on [runner {run_id}, attempt {attempt}](https://github.com/NavisWORLD/The-beast-box-/actions/runs/{run_id}/attempts/{attempt}). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.",
                     r, "README parity line")
    # Validate every replacement before writing either file; malformed templates fail closed.
    test.write_text(t, encoding="utf-8")
    readme.write_text(r, encoding="utf-8")
    print(f"export receipt stamped: step {steps}, graph {graph_sha}, run {run_id}/{attempt}")


if __name__ == "__main__":
    stamp(Path.cwd(), os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"])
