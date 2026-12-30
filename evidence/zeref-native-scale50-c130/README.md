# Native 50M capacity and instruction experiment (cycle 130)

Research architecture: Cory Shane Davis, Cosmic Synapse Theory.
The verified immutable source is [cycle 130](https://github.com/NavisWORLD/The-beast-box-/releases/tag/zeref-006-cycle-130-d4c0bb79cc24), model SHA d4c0bb79cc24f187ab5139bf669ebe856b515c26cca42e959e19953b1ec70ea9, release tarball sha256 845e5e055ed89ec549a3229ac96b6b4584538322194a961b971f87e325c147db. Source code was read at 0a4bcfb149da7656ec32c03e3be300f93c7bbfac. Local execution PyTorch 2.16.0+cpu, tokenizers 0.22.2, four threads.

## Actual initial widening

Original 46 layers, 256 embedding width, four attention heads, 4096 vocabulary, 54 state, 62 conditioning, 32 Hebbian width; original FFN hidden 414. Existing `grow_width` adds 1117 hidden units to each FFN. Each unit adds 256 input weights, one bias, 256 outgoing weights. Therefore 23,635,866 + 46 * 1117 * 513 = 49,994,832 actual trainable parameters. No new layer or identity. Float32 raw parameter bytes 199,979,328; KV cache unchanged by FFN widening. These are parameter bytes, not measured ONNX or physical device memory.

Zero new output columns make initial residual exactly unchanged; new input rows are small deterministic random values. On the immutable checkpoint, `growth_rollback_receipt` reports exact zero max logit delta, identical rollback parameter hash, and conditioned forward exactly zero logit and Hebbian state differences. First gradient into new last-block output columns norm 1.53638446; new input rows start zero gradient and reach 0.04021151 on the second update. Two disposable optimizer updates, not a promoted model. Old checkpoint moments were previously found mismatched (#1646), so the independent diagnostic uses fresh AdamW in both arms. This does not reconstruct historical moments.

## Reproduce

Install the existing RAWRPHOS runtime, verify the released tarball against its .sha256 and extract the immutable accepted-checkpoint directory to the repository root (or supply --root pointing to the checked-out evidence and checkpoint directory). Then:

```
PYTHONPATH=models python scripts/zeref_scale50_preflight.py
PYTHONPATH=models python scripts/zeref_scale50_experiment.py --out /tmp/native-50m-audit --seeds 73013 73019 --acq 64 --stages 64 320
python scripts/zeref_scale50_audit.py /tmp/native-50m-audit
```

The experiment samples 302 hash-checked original TAUGHT rows from four existing train-only curricula. Two curriculum draws per update, random support-only identity association contrast, replay every eighth interference update. Two seeds, equal data and update counts, larger model uses more MACs (not compute-matched). Query templates are never used for optimization; taught identities and answers are deliberately exposed only in separate support forms, control associations never exposed. Teacher, retrieval, sensors and history are off in evaluation. Exact free-generation results and every failed row retained. English NLL on first eight separate existing clarity-heldout rows (up to 128 tokens each), not a whole language benchmark. This is an offline capacity and instruction diagnostic with bounded compute; not independent long-term general recollection unless measured, not deployed loop46, not full training/promotion, and not a scientific consciousness claim. Inference fast state is sequence-local. No simulated or recorded signals are repackaged as live device measurements. No raw training state or private conversations are published.

Production is unchanged. Use the existing normal line's explicit `grow_width=1117` only when authorized and all technical/config/rollback/export/isolation gates are satisfied. Behavior remains corrective education under measure-not-block.

## Prompt-shape correction and interrupted pilot

The original exploratory pilot used historical `Dad:`/`Zeref:` roles. Inspection of the actual trainer `scripts/zeref_chat_corpus.py`, `scripts/zeref_served_shape.py` and Pages `core.mjs` confirmed `user:` / `assistant:` is the current served and trained shape. The legacy pilot was interrupted, not scored as a completed comparison. Its entire partial journal and plan are retained here; baseline 0/8 all forms, immediate 1/8,1/8,2/8, after 64 mixed unrelated/replay updates 1/8,1/8,1/8, controls all zero. It is not comparable to the corrected serving-role arm. The corrected experiment uses actual role cues and native repetition settings; binding alpha warms after the first two updates. The hosted workflow runs two independent seeds on CPU with read-only permissions and no publication; it uploads every raw result even on failure. Only normal training can promote a model.
