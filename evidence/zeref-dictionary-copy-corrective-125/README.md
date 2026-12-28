# Dictionary source-context copy diagnostic, actual cycle 125 pin

This is a disposable diagnostic, not live learning or independent recollection. Exact checkpoint c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00 at 58,224. No production modification or dispatch. New dictionary tranche 17 was staged on the reviewed corpus branch, not promoted to the pin. The eight evaluation words are disjoint from the 37 support rows, and query templates and exact answer strings are disjoint. Retrieval supplied only explicit labelled source context in the positive arm, not a live teacher; history and senses absent. Scored examples were never optimized. These are exploratory diagnostic forms, not a claimed final held-out graduation test.

The baseline ran all 16 native free-generation rows with the existing decoder: exact 0/8 source context, 0/8 no-context. The entire expected answer survived assembled prompt and tokenizer for all eight source-context rows. Thus the copy failure is not a missing/truncated source payload in these fixtures.

A direct-answer/usage supervised corrective applies 48 ordinary AdamW optimizer updates, LR 0.0003, clip 1, frozen source checkpoint, same support order on both arms. Last1 updates the final block plus normalization; last4 updates the last four blocks plus normalization. No durable cache, no disk checkpoint write, no alteration to production architecture. Both accepted 48/48. Last1 repeated support CE fell 4.540617 to 4.117545; last4 4.398069 to 3.703650. Both remained exact 0/8 for context and 0/8 controls. Last4 produced the usage label `Example:` in every definition answer (8/8 across context/control), clear format bleed, not generalized answer binding. No pass or recollection claim. No further tuning on these evaluated forms was performed.

Evidence: baseline.json (16 rows), last1.json (64 rows), last4.json (64 rows), audit.json (independent hash/score/split and matched-dose audit). All 144 journal rows preserved; no dropped rows. Base weights SHA verified before and after each disposable arm; frozen tensor hashes rechecked. Complete verbatim replies in the JSON files.

Reproduce from repository root with an authorized local exact accepted-checkpoint directory and installed native CPU dependencies. Use new output paths, not the archived files:

```
python evidence/zeref-dictionary-copy-corrective-125/reproduce_baseline.py --checkpoint /path/to/accepted-checkpoint --out /tmp/dict-baseline.json
python evidence/zeref-dictionary-copy-corrective-125/reproduce_corrective.py --checkpoint /path/to/accepted-checkpoint --prior /tmp/dict-baseline.json --last-blocks 1 --out /tmp/dict-last1.json
python evidence/zeref-dictionary-copy-corrective-125/reproduce_corrective.py --checkpoint /path/to/accepted-checkpoint --prior /tmp/dict-baseline.json --last-blocks 4 --out /tmp/dict-last4.json
python evidence/zeref-dictionary-copy-corrective-125/verify.py
```

The archived run used identical code except path parameterization for reproduction. The independent verifier does not load a model or accept a claimed score without recalculating it from the verbatim reply.
