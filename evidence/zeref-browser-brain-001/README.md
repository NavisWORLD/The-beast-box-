# Zeref's in-browser brain: export record (2026-12-31)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 60464, SHA-256 `e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069`, release `zeref-006-cycle-132-e7350f7288c0`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into five chunks under 50 MB. Verified total 206,285,266 bytes; graph SHA-256 `8b0e2badcae22fbb4a2035e84e31795f3ae26d46902207f4b71578a42890515c`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Verified on runner [52936061307](https://github.com/NavisWORLD/The-beast-box-/actions/runs/52936061307), including contract tests and chunk/tokenizer verification. The earlier export also passed 9/9 and produced the same graph digest, but failed the README-format guard before publication.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
