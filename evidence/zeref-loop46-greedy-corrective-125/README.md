# Native train-only greedy first-divergence corrective

Actual cycle125 pin and verified release unchanged. Seed4629 and identical train/dev plan, matched optimizer and prompt sequence to disposable last-block arm. Reserved test identities/answers/prompts never trained or scored. The first wrong target at a causal correct prefix identifies the first raw-argmax divergence, including premature or missing EOS. The bounded token penalty computes correct target logit minus strongest full-vocab competitor, T*softplus((.25-margin)/T) with T=.5, then 10*tanh(loss/10), mean plus earliest failed position. Alpha warmup only after native core opens. Train-only multi-form and authorized dev statement support; no scoring template optimized. Two new finite-gradient/EOS tests passed.

736/736 accepted steps, 640 greedy objective steps, 41,218 canonical positions once each, 2,144 counterfactual forwards, zero persistent and counterfactual writes. 812 verified journal rows, 48 verbatim generation rows plus 24 raw prefix probes, dropped0. Exactly 12 disposable final native block tensors changed; production 46-layer base unchanged. No trained weight promoted/exported.

| Dev form | Corrective taught/control | Exact paired p | Baseline margin | Corrective margin | Corrective pair-cluster bootstrap 95% |
|---|---:|---:|---:|---:|---:|
| Original |0/8,0/8|1|7.703|5.441|[3.051,8.315]|
| Alternate |1/8,0/8|.5|6.006|5.793|[2.962,9.241]|
| Paraphrase |0/8,0/8|1|4.512|2.392|[-.863,5.189]|

This is one real alternate-form exact recovery versus none in the matched last-layer-only arm, but not reliable transfer and did not reach preregistered targets. Raw unpenalized correct-prefix probes mean exact prefix 3.0/2.375/1.875 tokens; premature raw EOS first wrong 5/8,3/8,4/8; all raw correct logits rank first 0. The raw probes are not exact serving argmax because actual Engine.complete applies repetition penalty 1.15 and no-repeat trigram. The exact scoring runs retained the default decoder throughout. One alternate exact result despite raw first-divergence indicates these are distinct metrics. All old scored rows remain in the journal; no adjustment or exclusion.

## Callable decoder feasibility audit

The decoder defaults were read from current native Engine and verified against actual tokenizer width4096. `python -m scripts.zeref_loop46_decoder_aware audit CHECKPOINT PLAN` records full canonical token path, repeated token positions and any positions blocked by unchanged no-repeat-ngram policy. On seed4629 dev, all 8 taught answers repeat a token; one taught canonical path `place3111173` contains four token20 consecutively and is blocked at the fourth repetition. Other tokenizations of the same text may exist; canonical-path blocked is not proof of textual impossibility. All old scores remain. Hosted seed4617 test 13/16 taught repeated token IDs, zero canonical path blocked. This does not explain 0 exact across feasible labels and is not a reason to loosen production anti-repeat constraints. The next prespecified development diagnostic mirrors both repetition and no-repeat transforms on correct prefixes, and checks canonical path feasibility for all labels before training. No target selected for measured model behavior.

Reproduce raw run `python -m scripts.zeref_loop46_greedy_corrective CHECKPOINT OUT`, then restore archived events.jsonl and baseline capacity events.jsonl from gzip and run `python -m scripts.zeref_loop46_greedy_audit CHECKPOINT OUT BASELINE`. Feasibility data for both plans included. No live routing claim, no production change.
