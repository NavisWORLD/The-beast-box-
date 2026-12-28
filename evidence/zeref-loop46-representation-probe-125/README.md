# Native prompt-only form transfer geometry probe

Same cycle 125 base and hosted #1578 sidecar as the adjacent compute probe. Exact hosted plan from run 52232406108, artifact 18024393506; sidecar SHA b72699ad63c8debfbd883a11d7e22132111cb123dcf574b07d8a180cde73308c. Sixteen dev identities, all four prompt forms, no answer tokens in the input, fixed2 native recurrence, no teacher, retrieval, senses, history or optimizer. Every query is the exact dev plan string. 64 prompt records plus lock and measurement, hash chain independently verified, zero dropped.

At the final answer-boundary position, nearest statement-form identity retrieval among 16 identities:

| Form | Native base h | Native loop h | HER54 state |
|---|---:|---:|---:|
| Original | 11/16 | 11/16 | 1/16 |
| Alternate | 4/16 | 4/16 | 2/16 |
| Paraphrase | 1/16 | 1/16 | 1/16 |

On the taught subset alone, nearest identity after loop is 5/8 original, 2/8 alternate and 1/8 paraphrase. After-loop mean same-identity minus other-identity cosine gaps are 0.028964, 0.023097 and 0.007646 respectively. The native loop in this measured ablation barely changes the separability of the final prompt position, and paraphrase identity geometry is near chance. This is not a proof of causal insufficiency or independent recollection. It motivates a bounded, train-only cross-form identity consistency correction, compared against the matched sidecar and disposable last-layer diagnostics.

Reproduce `python -m scripts.zeref_loop46_representation_probe CHECKPOINT SIDECAR EXPECTED_SHA HOSTED_PLAN OUT`. To audit archived matrices, restore `events.jsonl.gz` as `events.jsonl` then run `python -m scripts.zeref_loop46_representation_audit OUT HOSTED_PLAN` with exact hosted plan from the source run. No production files or weights changed.
