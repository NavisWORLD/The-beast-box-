# Native 50M short-output corrective and English-anchor pilot

Research: Cory Shane Davis / CST. No production mutation. Disposable 49,994,832 parameter base, exact C130 parent d4c0bb79cc24f187ab5139bf669ebe856b515c26cca42e959e19953b1ec70ea9, same fresh AdamW, 128 actual updates each, verified source English train gzip SHA a1ac229612f9abb9201bcc43381a75b0af2acbeaf7519a8d53979a3c44888757, pinned official English heldout separate (961 scored tokens, first eight rows). Ordinary arm draws two original curriculum rows; exact arm replaces the second row every other step with the reviewed native exact-output pack (64 drawn). Both use the same public English anchor sample each step and loss coefficient .25. No live signals, persistence, teacher, retrieval, or history at query. 8 previously frozen and globally denylisted diagnostic literal instructions; no optimization on their prompts/answers. 312 journal rows, every update and prediction independently checked, all 256 updates recorded, English draw IDs identical, no discarded rows. Training positions differ (10887 vs 10259), no compute-matched claim.

| Arm | Baseline | 64 updates | 128 updates |
|---|---:|---:|---:|
| Ordinary + English NLL | 5.051570 | 5.137067 | 5.154910 |
| Exact + English NLL | 5.051570 | 5.125103 | 5.157839 |
| Ordinary literal exact | 0/8 | 0/8 | 0/8 |
| Exact literal exact | 0/8 | 0/8 | 0/8 |

Under strict exact scoring, " No." is not the requested "No" because punctuation is an additional character; raw replies preserved. The exact arm replied " PLV" to the yellow notebook question, where PLV was a learned practice copy code. This is a wrong-task answer intrusion, a concrete root failure beyond ingestion. English drift was modest in this pilot, but both arms had the anchor; no isolated causal claim that anchor alone accounts for difference versus earlier experiments. Literal transfer still unproven. A semantic response evaluation is distinct from exact-format compliance. The code correction from #1648 is technically real, not a behavioral success claim. Regular native training run 52823245642 was separately triggered and never uses these disposable weights.

Reproduce from verified C130 release extracted as accepted-checkpoint, the existing public English train gzip at the manifest's immutable branch commit saved as english-train.jsonl.gz, and native RAWRPHOS CPU runtime: `PYTHONPATH=models python scripts/zeref_exact_correction_probe.py`. The committed source substitutes the repository module import name for the local pilot filename; calculation unchanged.
