# Native actual adaptive compute probe, cycle 125

No production changes; exact pin 58,224, checkpoint c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00. Public release archive SHA 2726d21c8dc4425aeb614260f6947185e3b15cecdf32d97bc85a5b7505defbc0, verified before extraction. Existing hosted #1578 artifact 18024393506 from run 52232406108, ZIP SHA c42e30e5cb706393486f7bc8b0158d74fea260d62dab296269ceec1663d96711, sidecar SHA b72699ad63c8debfbd883a11d7e22132111cb123dcf574b07d8a180cde73308c. Source main 92d6235e3c409d4d79ae491f099a10b78a4abde4. Torch 2.6.0+cpu, one thread, same weights in every arm.

Fresh seed 4633, eight dev pairs to calibrate tau and eight disjoint cold control test pairs. No training, teacher, retrieval, senses or history. Cold random labels have no exposure and cannot measure independent recollection. 16 native generations per arm, alternating arm order per query. All replies are verbatim, with 51 chain rows and 48 reply hashes, zero dropped or counterfactual writes.

| Measurement | Adaptive | Fixed2 | Fixed4 |
|---|---:|---:|---:|
| Actual generation J histogram | 209/228/112/0 | 0/560/0/0 | 0/0/0/526 |
| Mean generation J | 1.823315 | 2.0 | 4.0 |
| Extra loop MAC per token | 307537.907 | 324638 | 518204 |
| Median whole generation latency (ms) | 473.145 | 555.421 | 376.429 |
| Median peak unique loop storage bytes | 100764 | 67176 | 134352 |
| Teacher-forced J | 1.978648 | 2 | 4 |
| Teacher-forced NLL | 3.090389 | 3.115048 | 3.014691 |
| Cold exact labels | 0/16 | 0/16 | 0/16 |

Adaptive executed 40.6531% fewer extra loop MACs/token than fixed4 and 5.27% fewer than fixed2 in this native generation probe. Actual stopped-token compute is demonstrated. Fixed4 remained faster on this CPU despite using more arithmetic, and its held-out NLL was lower. Same-weight teacher-forced adaptive matched fixed2 compute within 0.022 passes/token, with lower NLL on this specific cold-label probe. This is not an independently fitted arm comparison or generalization/recollection success, and does not establish whole-model speedup or live routing eligibility.

Reproduction: run `python -m scripts.zeref_loop46_compute_probe CHECKPOINT SIDECAR EXPECTED_SIDECAR_SHA OUT`, then `python -m scripts.zeref_loop46_compute_probe_audit OUT`. The archived JSONL is gzip-compressed; restore as events.jsonl before auditing. Source checkpoint and weights are not republished.
