# Zeref's in-browser brain: export record (2027-01-02)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 63024, SHA-256 `d7ae865be44169a1a4b5e483d3a57e994b0f4edd14bf401b496b873fa2797856`, release `zeref-006-cycle-140-d7ae865be441`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into 5 chunks under 50 MiB. Verified total 206,285,266 bytes; graph SHA-256 `8853733c56ecae0fb41cd69a690c3964a26e1e70c35fc97804cfeeb9d9249063`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Exported on [runner 53353704814, attempt 1](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53353704814/attempts/1). Contract and chunk/tokenizer verification are required by the publication workflow after this stamp.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
