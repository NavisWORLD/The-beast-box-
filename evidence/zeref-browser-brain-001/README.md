# Zeref's in-browser brain: export record (2027-01-02)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 62704, SHA-256 `ceba4735766d5fdca48dbb7101e44b0c66d5b8f6138886ee2484bffbc7250640`, release `zeref-006-cycle-139-ceba4735766d`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into 5 chunks under 50 MiB. Verified total 206,285,276 bytes; graph SHA-256 `b1247b7ef1a4db6fdc7022a682416f473411d76228d6b89314786168b5550e30`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Exported on [runner 53315855349, attempt 1](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53315855349/attempts/1). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
