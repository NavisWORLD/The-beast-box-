# Zeref, cycle 126 | isolated CPU correction and matched compute

Checkpoint d72736d01d699b039d096a9972175c8a7381c4cdefb6d0e63238e184473c5508.
Base weights frozen. No new serving weights, no routing change, no private inputs, no recorded cond62 claim.
All generated replies are verbatim. No model, optimizer state, owner transcripts or scored references are added to the training pool.

## What changed

The first diagnostic fitted four 192-update controls to 153 short TAUGHT dialogue rows. Two distinct training topics are sampled per step. Sum answer NLL including EOS separately for each assignment. For each prompt use m = wrong NLL minus correct NLL. Add the mean plus 0.25 times the maximum of 0.5 softplus((ln 9 - m)/0.5). The derivative with respect to m for the individual penalty is between -1 and 0. The swap mean cancels any additive answer bias. The max term intentionally emphasizes the weaker direction and does not have this invariance. Output and core gradient opened at step 1. Ponder began ramping after improved development form recognition at step 64 in the full arm. This is a weak proxy.

Bypass scored 2/16 form hits and 7 drift flags. Full scored 6/16 with 0 flags. All 473 tokens took two passes. Ordinary scored 7/16. None of the four full-arm explanations actually gave the requested reason on manual review. A greeting near-match scored 0.833 by normalized SequenceMatcher. This is an exploratory wording test, with no exact normalized query overlap, not evidence of independent recall. The drift rule only detects a few phrases.

The second diagnostic reproduced the full fit and updated only the halt head for 160 steps. Targets use training-only entropy, top-two margin, KL and improvement at depth 4. No extra vocabulary readout runs at inference. Dev-frozen threshold produced J = 1.9073 and NLL 7.11072 on the historical context set. Fixed1 did better at 6.84334. Zero of 20 exact.

The third diagnostic trained 192 steps with context intent/topic swaps and dialogue rehearsal, then 176 halt steps. Context topics, answers and question templates are separated by the existing #1599 plan. The cohort is reused for diagnosis. No claim of a fresh confirmatory test. Four arms share the same weights. Dev J = 1.99261 with tau = 0.742985. All missed 20/20. These rows contain the context. They do not measure independent recall.

| Mixed arm | Forced answer NLL | Forced histogram J1 to J4 | Extra dense MAC/token | Decode ms/prompt | Peak loop cache bytes |
| --- | ---: | --- | ---: | ---: | ---: |
| fixed1 | 4.23950 | 1057/0/0/0 | 227855 | 246.9 | 80860 |
| fixed2 | 4.23161 | 0/1057/0/0 | 324638 | 185.8 | 161720 |
| fixed4 | 4.24413 | 0/0/0/1057 | 518204 | 185.1 | 323440 |
| cumulative | 4.24164 | 110/825/122/0 | 325737 | 177.9 | 242580 |
| synchronized budget | 4.21974 | 84/931/0/42 | 324638 | unmeasured | unmeasured |

Single host single pass timings include noise and variable reply length. Only forced rows share denominators. Mean cumulative J easy/hard 2.002/2.020. Intent margin -0.221, nominal normal CI [-1.373, 0.932] across just five blocks. Topic margin 1.912, CI [0.232, 3.591]. Neither reaches ln 9.

The optional budget experiment is restricted to no-grad single positions of concurrent synthetic streams in one cohort. Do not combine users. Use first-pass hazards only. Let g be the minimum of floor(batch/3), floor(number meeting tau divided by two), and count below tau. Allocate the top 2g to depth 1 and bottom g to depth 4. All others get 2. Total passes equal 2g + 4g + 2(batch - 3g) = 2 batch. Stopped tokens are removed from active sets. The two arms used exactly 2114 passes over 1057 positions and 78 answer tokens. Sorting, indexing and memory costs are outside dense MACs. Under the synchronized comparison the reduction was only 0.01187 nats, with three of five blocks improving. Descriptive block sign-flip fraction 0.375. Shared batching couples streams. No superiority or mobile routing claim.

## Reproduce

Set PYTHONPATH=models:. and OMP_NUM_THREADS=1 at repo root with the native CPU training dependencies. Invoke python -m scripts.zeref_intent_transfer126 CHECKPOINT NEW_DIR, then scripts.zeref_depth_distill126 and scripts.zeref_matched126 the same way with different absent directories. Use python -m scripts.zeref_doors126 CHECKPOINT for the unassisted local doors. A real owner device is a separate test.

Run python -m scripts.zeref_transfer_audit126 and python -m pytest -q tests/test_zeref_transfer126.py. Compressed journals use the native append-only SHA256 Chain format. Each summary pins the original head. Times will vary. Training probes are functional, no persistent mutations. Only canonical generated streams commit once per processed token to local caches. No counterfactual commitment. No checkpoint promotion. No behavioral gate.

[Cycle receipts](cycle126.json) extract verbatim synthetic outputs and lesson exposure totals from workflow 52235454316 artifacts 18031586071 and 18030933355 plus 12 local door turns. Original reference prompts and gold labels from that run are omitted. The historical folded fixture commit differs from the current Pages head. Its outputs are not a fresh browser test. [Audit](audit.json) recounts existing cycle hit flags and validates shadow events and scores. All three shadow runs preserve every decoded row including empty outputs.
