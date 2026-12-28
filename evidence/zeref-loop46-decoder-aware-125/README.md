# Fresh decoder-aware greedy correction, cycle 125 dev only

Same verified public cycle125 base, no production changes. Prior measured raw prefix loss did not model unchanged Engine repetition_penalty=1.15 and no_repeat_ngram=3. This diagnostic mirrors those generation transforms on the correct causal answer prefix before computing the bounded first-divergence loss. An infeasible canonical target is detected before any optimizer update, not silently discarded after scoring. Other alternative token paths may exist; no textual impossibility claim. Exact scorer, default decoding policy, temperature0 and cap12 unchanged. Existing #1578/seed4629 scores untouched.

Prespecified first all-canonical-feasible plan from seeds4641..4740: seed4641 had one train blocked path, seed4642 one reserved test blocked path, seed4643 was first with zero blocked all splits. No model outcomes used in selection, all feasibility attempts journaled. Eight train pairs, eight dev pairs, sixteen reserved test pairs never prepared or scored. Six train epochs, 64 consolidation updates, 24 statement-only dev exposures; exact same native last-block+loop initialization, train/support inputs, order and optimizer in raw and decoder-aware arms. No scored query templates or control labels trained. Actual native scorer used unchanged anti-repeat for both arms.

| Dev form | Raw exact taught/control | Decoder-aware exact taught/control | Raw NLL | Decoder-aware NLL | Raw mean decoder prefix tokens | Aware mean decoder prefix tokens |
|---|---:|---:|---:|---:|---:|---:|
| Original |0/8,0/8|0/8,0/8|3.525|2.439|1.25|1.50|
| Alternate |0/8,0/8|0/8,0/8|2.561|2.466|.75|1.625|
| Paraphrase |0/8,0/8|0/8,0/8|3.100|3.043|.875|.75|

Aware mean interaction margins 1.921,1.347,.997 nats; pair-cluster bootstrap 95% intervals [.351,3.534], [.285,2.493], [.303,1.684]. All means below ln9, all paired exact p=1.0, no independent recollection. Raw means 1.587,1.742,.700. Decoder-aware reduces teacher-forced NLL across forms and improves measured prefix on original/alternate, but no exact gains in this smaller fresh dev comparison. No retained behavior claim or delayed measurement from zero exact. The diagnostic was not promoted.

Per arm 304/304 optimizer updates accepted, 18,082 logical canonical positions, 944 counterfactual forwards, 256 greedy objective steps, zero persistent/counterfactual writes. Total 759 verified hash-chain rows, 96 verbatim replies, 48 read-only decoder prefix probes, dropped0. Independently audited source plan, all prespecified feasibility attempts, token accounting, matched actual prompt schedule, exact replies, confidence intervals and unchanged scope. Two decoder transformation tests passed. Existing full pytest suite receives a lightweight archive hash-chain/reply audit test, not a duplicate workflow or paid compute.

Reproduce `python -m scripts.zeref_loop46_decoder_aware run CHECKPOINT OUT`, then `python -m scripts.zeref_loop46_decoder_aware_audit CHECKPOINT OUT`; restore events.jsonl.gz before audit. Callable prior-label audit: `python -m scripts.zeref_loop46_decoder_aware audit CHECKPOINT PLAN`. No production routing/pin change, no new QPU, no awake claim. The next measured bottleneck remains form-sensitive identity representation and full autoregressive acquisition, not merely canonical decoding constraints.
