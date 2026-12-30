# Native C131 storage experiment (shadow, no live route)

Research architecture: Cory Shane Davis, Cosmic Synapse Theory. The immutable 49,994,832-parameter pin 60,144 remains the public FP32 graph. The source checkpoint is `78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554`. Source ONNX SHA-256 `b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57`. Five published chunks verified before joining. No model substitution, training, QPU, or production deployment.

| Arm | Bytes | Exact published CPU panel | Actual Pages WASM runtime in Node |
|---|---:|---:|---:|
| Original FP32 | 206,285,266 | 9/9 | 9/9 |
| Dynamic FFN INT8, per-channel | 98,620,713 | 8/9 | not run |
| FFN INT8 weight-only DequantizeLinear | 98,541,352 | 7/9 | not run |
| FP16 storage of 186 large weights, cast to FP32 immediately before single consumer | 105,876,450 | 9/9 | 9/9 |

The final candidate's SHA-256 is `191a9b71591c8d3b218b6c99610b9401a73ed473f28930c24303cefc44d12252`. Storage shrank 48.7%; all operators compute FP32 after the cast, keeping bias/small state/Hebbian storage unchanged. Max absolute first-step logit differences on two zero/alternating synthetic cond62 arms: .006566/.006266, fast-state displacement norm .000385/.000393. Raw token traces are in JSON (`fp16-latecast-cpu.json`, both failing INT8 arms retained). These published nine prompts are a known regression panel, not an unseen semantic or quantization benchmark.

The matched serial Node WASM process runs explicitly disposed step input/output/cache tensors. FP32 peak RSS 1,198,304 KiB vs FP16 storage 951,552 KiB, 20.6% lower. Nine replies took 15.043s vs 27.487s total in this local run: storage saves download/host memory but repeated casts cost compute. Session build 4.121s vs 2.016s. RSS includes Node/runtime/host allocations, not browser RAM or iOS physical peak. **No iPhone fit claim**; the experiment is not routed. The separate Chromium test workflow measures actual browser parity at phone-size viewport, explicitly not real mobile memory. A generalization panel, positive mobile memory evidence and a verified conservative preflight are still owed before an optional mobile route.

Reproduce with Python 3.12, ONNX 1.24.0, ONNX Runtime 1.32.0, NumPy 2.6.0; Node 24 on the exact Pages vendored ONNX WASM runtime. The workflow fetches and checks all immutable public source files. `scripts/zeref_storage_shadow.py --graph source.onnx --manifest manifest.json --reference parity-reference.json --out build` uses only the reviewed input file. `node scripts/zeref_storage_wasm_shadow.mjs build/large-weight-fp16-latecast.onnx parity-reference.json path/to/ort` tests CPU-hosted WASM; `scripts/zeref_storage_browser_shadow.py` tests a real browser on the derived graph. The shadow workflow writes only evidence artifacts, never a release or production checkpoint.
