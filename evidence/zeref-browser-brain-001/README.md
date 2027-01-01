# Zeref's in-browser brain: export record (2027-01-01)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 61744, SHA-256 `860bfe45c6527cfd56eaaefeb31eb37d2a24a1c604ca4d69258632201c51b4b3`, release `zeref-006-cycle-136-860bfe45c652`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into 5 chunks under 50 MiB. Verified total 206,285,266 bytes; graph SHA-256 `607d0176d7732eedd17e858c570366eaf1434c4271c68211a9c72b7f8b6350dc`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Exported on [runner 53206432408, attempt 1](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53206432408/attempts/1). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
