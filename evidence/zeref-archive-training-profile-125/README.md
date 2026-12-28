# Native archive training profile, cycle125

Explicit disposable profile, no normal continuation dispatch or promotion.
Checkpoint c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00
(pin 58,224), existing native 46-layer model and tick-synapse kernel.
The selected public corpus is evidence/zeref-talk-lessons/dialogue.jsonl
at main 72ca67d8cb13865696bb567a6b56380c20c93da9;
SHA 61a2faef5260f9aeed2cf29cc3b22a23be624f417711e0ff1c445faedbce7be6.
193 public CC-BY-SA-4.0 dictionary lessons with explicit teacher review
and Wiktionary provenance admitted. Existing 5,827 oracle hashes and
262 gate prompts screened; zero collisions and invalid rows.
32 actual, distinct encoded rows selected in source order, no scored
evaluation identities or prompts used. Four batches, 8 per batch,
matched across all three arms. The optimizer trained only the normal
final normalization parameters; all other base parameters frozen.

At each accepted optimizer update the experimental training hook runs
the unchanged native tick-synapse function with the usual token-embedding
post-activity on those actual training rows, once per update.
The mixed archive pre uses the established #1589 row-lane audit
projection into slots42-53; correct means ordered table lanes, not a
natural semantic correspondence. Shuffled rotates the same rows,
zero is absent. No live vector or live measurement. Current production
cond62 is not overridden: forward conditioning in this isolated
diagnostic is zero so the optimizer doses are exactly matched.
No runtime hook is enabled by default, and artifacts contain only
experimental parameters, never a promotable checkpoint.

| Arm | Optimizer steps | Archive writes | Actual net change in slots42-53 |
|---|---:|---:|---:|
| correct | 4 | 4 | 0.00016682194083152696 |
| shuffled | 4 | 4 | 0.00016682767016646608 |
| zero | 4 | 0 | 0 |

Correct-shuffled exact final tensor difference in slots42-53
0.0000058334457799632705; other slots exactly zero difference.
The real training losses and final norm tensor are identical across
all arms, so this does not establish language benefit or justify live
routing. Active arms changed only cond_in.weight plus norm.weight;
zero arm changed norm.weight only. All output tensors reload exactly,
original cond_in tensor and source checkpoint preserved.
Each arm consumed 524,288 counts in four bounded chunks, dropped 0
within the planned prefix, 10,829,824 explicitly not attempted.
Full 11,354,112 count coverage is the separate merged #1589 audit.

Mixed table source verified twice, chunk SHA verified before use,
7,770,112 historical IBM hardware, 3,584,000 legacy UNVERIFIED,
1,024 simulator counts excluded. Label DERIVED from mixed RECORDED and
UNVERIFIED counts. No acquisition order semantics or hardware claim.

Two independent executions returned byte-identical journals, all
12 journal rows recomputed against the verified table, actual source
row hashes, and native persisted weights. The three serialized tensor
hashes match the summary. Re-run:

```sh
python -m scripts.zeref_archive_training_profile \
  --table table.bin --checkpoint accepted-checkpoint \
  --corpus evidence/zeref-talk-lessons/dialogue.jsonl \
  --out build/archive-profile --profile archive-native-training-diagnostic/v1 \
  --updates 4
```

No source checkpoint or pin changes, no paid service, Azure, QPU or
live write. Future integration through normal candidate selection
would require a reviewed source-to-slot semantic contract and paired
language/retention evidence; this profile is technical diagnostic only.
