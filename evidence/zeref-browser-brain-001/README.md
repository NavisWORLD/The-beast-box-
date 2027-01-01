# Zeref's in-browser brain: export record (2027-01-01)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 61424, SHA-256 `3cd6213c4f75f31550a9a0ef6af2f14c23342ffe793745deea314722be4c4443`, release `zeref-006-cycle-135-3cd6213c4f75`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into 5 chunks under 50 MiB. Verified total 206,285,266 bytes; graph SHA-256 `46900a6281b554bab271ee8721079e3e43a0721387e3bf9dd93d46d311796c85`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Exported on [runner 53117709869, attempt 1](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53117709869/attempts/1). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
