# Bounded fresh native last-block intent capacity diagnostic

Triggered by measured frozen intent holdout failure in source journal c3d79e4014bb16d77f7cd30a6ede6d61132c53e562c8bf79ea07a18da5186f3e. Plan locked after the initial failure and before its own optimization/evaluation, seed4661, fresh train/dev topics and exact answers/questions/prompts all disjoint from the preceding train/dev/test. No new test split was scored or tuned. Same ordinary contextual fact families, fresh natural question templates. Twelve training epochs, five symmetric contrast blocks, same native model and loop initialization, prompt order and dose in frozen and disposable final native layer arms. Base checkpoint unchanged. Exact zero-readout cache output matches native logits at initial checkpoint. No teacher, retrieval, senses, history, decoder or routing change.

| Fresh dev measurement | Frozen base + loop | Disposable last block + loop |
|---|---:|---:|
| Strict and normalized exact | 0/20 | 0/20 |
| Target mention | 0/20 | 0/20 |
| Intent margin | .7815 | .6080 |
| Topic margin | 1.6028 | 1.1987 |
| Teacher-forced NLL | 4.8901 | 5.0005 |
| Teacher-forced J | 1.9990 | 1.9971 |

The bounded native last-layer capacity correction did not improve this natural-intent transfer. Relative binding margin gains previously observed on random-label tasks do not generalize to this task at this dose. No explicit competing-answer mentions or exact replies in either arm; all forty replies mention neither accepted answer. Twelve final-block tensors changed only in the disposable arm. Every other native parameter hash remained identical; no trained base or sidecar emitted for production.

Per arm 60/60 accepted optimizer updates, 13,308 logical canonical positions, 720 counterfactual forwards, zero persistent/counterfactual writes. 164 verified hash-chain rows, 40 verbatim, dropped0. Actual tokenizer-level disjointness and exact reply hashes independently verified. Paired exact p1.0. Full confidence intervals and runtime compute in audit.json. No independent recollection, adaptive superiority, live routing, or wake claim. Reproduce `python -m scripts.zeref_loop46_intent_capacity lock OUT`, then `python -m scripts.zeref_loop46_intent_capacity run CHECKPOINT MAIN_RECEIPT OUT`; audit `python -m scripts.zeref_loop46_intent_capacity_audit CHECKPOINT OUT MAIN_RECEIPT` after decompressing archived events.jsonl.gz. No additional series selected after these dev results.
