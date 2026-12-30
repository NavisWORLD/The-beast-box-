# Zeref's in-browser brain: export record (2026-12-30)

`manifest.json` describes the verified export candidate for placement at https://navisworld.github.io/NavisWORLD/zeref-brain/ (repo NavisWORLD/NavisWORLD, `docs/zeref-brain/`). Placement and live browser parity must be checked separately.

- Source: pinned checkpoint step 60144, SHA-256 `78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554`, release `zeref-006-cycle-131-78b074e52815`.
- Exporter: `scripts/zeref_onnx_export.py`. The fp32 per-token ONNX step graph includes the Hebbian time loop and is split into five chunks under 50 MB. Verified total 206,285,266 bytes; graph SHA-256 `b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57`.
- Python parity (ONNX Runtime CPU versus torch Engine, greedy): 9/9 token for token. Verified on original runner [52843010175](https://github.com/NavisWORLD/The-beast-box-/actions/runs/52843010175). The exact manifest and chunk digests are unchanged from that run.
- JS/WASM parity of this new pin and live placement: pending the ordinary release and Pages verification. Older-pin JS measurements are not attributed to this graph.
- No private data, device measurement, new QPU or consciousness claim. Pin unchanged by this export evidence.

Reproduce: `pip install onnx onnxruntime onnxslim`, then `python scripts/zeref_onnx_export.py --checkpoint <accepted-checkpoint> --out <dir>`. Record versions from manifest.json.
