# Zeref's in-browser brain: export record (2026-12-31)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 60784, SHA-256 `f7fac5cecba6506da70309f9b5140f1cd4e3b08a7325f87aa83705b7c4c2cfba`, release `zeref-006-cycle-133-f7fac5cecba6`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into 5 chunks under 50 MiB. Verified total 206,285,266 bytes; graph SHA-256 `5f5d9e26396853ee645b71c205024dee4d627dadbe9fa86d8d6f576de1f16b38`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Exported on [runner 53044769854, attempt 1](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53044769854/attempts/1). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
