# Earth learning at cycle 128

Offline, reproducible study. Base artifact 18130086697 from run 52472134240. No live routing, pin mutation, owner dialogue, sensor access or durable memory writes. Support examples are original instructional material. Every reply in the records is verbatim. Do not feed this folder to training.

## Main finding

A positive answer likelihood margin survived interference while exact generation collapsed. The first-token corrective recovered 5, 3 and 4 of 16 original, alternate and paraphrase labels immediately. At 640 updates the counts were 1, 4 and 1. At 1280 all were zero. All corresponding cold controls were zero. The independent test of new identities with only a private support fast matrix was 0/12 against 0/12. Copy failed even when tokenization preserved the target. The separate 128-step copy follow-up changed the label for the same name and trained both directions. Both pre and post were 0/16 on fresh, disjoint receipt codes. Numbers refer to this short-code protocol only.

## Reproduction

Run from the repository root with PYTHONPATH=.:models:scripts and OMP_NUM_THREADS=1. Use empty output directories. Set CK to the accepted-checkpoint directory and OUT to an empty working directory. CPU training used torch 2.16.0+cpu, tokenizers 0.21.4, Python 3.12. Train and score in separate processes to limit peak memory.

```sh
for arm in ce replay ordinary full corrective; do
  python -m scripts.zeref_earth46 "$CK" "$OUT/$arm" "$arm"
done
python -m scripts.zeref_earth46_score "$CK" "$OUT"/{ce,replay,ordinary,full,corrective}
for arm in full corrective; do
  python -m scripts.zeref_earth46_probe "$CK" "$OUT/$arm" "$OUT/ordinary"
done
python -m scripts.zeref_earth46_copy "$CK" "$OUT/corrective" "$OUT/copy"
python -m scripts.zeref_earth46_audit "$OUT/audit" "$OUT"/{ce,replay,ordinary,full,corrective}
```

The separate local export used torch 2.8.0+cpu and ONNX's pure reference evaluator. Run `python -m scripts.zeref_earth46_export "$CK" "$OUT/corrective" "$OUT/export"`. The extra receipts here are the resulting probe.json named export.json, copy/copy.json and copy/0.json named copy-step.json. Three fresh prompts with prefill and two decode steps checked depth, greedy ID, logits and fast matrix with absent conditioning. This is a development graph. No claim of the browser production suite, ONNX Runtime parity or browser support for dynamic gathers. The live v1 contract requires four executed passes and tau .99. Do not stamp that contract on this graph.

## Reading the receipts

For each arm and each K, join replies in order to queries.json. Each pair is [verbatim text, EOS observed]. Require EOS and exactly the native leading space plus answer within eight tokens. Original is a support template. Alternate and paraphrase share exposed identities but have unseen templates. Cold controls have different identities and answers, so a zero control rate alone is weak evidence. The separate probe uses new identities, codes and templates with statement-only exposure, keeps only the fast matrix, and clears all attention history. No optimizer sees those items. All contexts here are short. Long folded memory and device persistence remain untested.

Each arm uses 1560 updates, 3120 correct examples, 139488 unpadded input positions across correct examples including prefix, identical correct-example multiset and one seed. Padding is causal suffix only. No state persists between training rows. The first 88 updates introduce the 110 screened rows plus 66 spaced reviews at offsets 1, 4 and 16. Then 128 support updates and 64 distractors run blocked for CE and interleaved for replay and the other arms. K counts only subsequent unrelated updates without replay. Baseline arms execute zero-coefficient comparisons. Matched optimizer and sample budgets do not imply equal wall time or FLOPs. The ordinary adapter has 229054 parameters versus 229191. Timing in arms is median CPU time per unpadded sequence from the boundary through the head under shared load. Dense MACs and cache bytes cover only incremental loop work. Matched allocates the fixed2 pass budget among concurrent rows at each position. It degenerated to fixed2. No adaptive win.

Summed response NLL includes EOS. Swapping answers makes any identity-independent additive answer cost occur once on both sides and cancel. The soft penalty is T softplus((ln 9 - M)/T) with derivative -sigmoid((ln 9 - M)/T), T=.5. Alpha ramps after nonzero output and core gradients. Hard CE differentiates only the selected path. Soft CE carries the halting gradient. The corrective adds .2 times softplus(.5 + strongest competing first logit - correct first logit). Ponder remained zero at 0/8 dev. The dev CDF selects tau nearest mean depth two before held-out scoring. Training uses .75. Margin intervals use the descriptive normal approximation across eight pairs, with exact one-sided paired sign tests for free replies. Small samples and multiple exploratory comparisons preclude a generalization claim.

## Coupled stability and accounting

For N=(x12,x42), N'=sin(PN+b) preserves the 54-dimensional unit box. Its fixed-input Jacobian is diag(cos(PN+b))P. The product norm over time is at most the product of the step operator norms. A uniform bound q below one gives q^t for a common external matrix trajectory. Spectral radius alone does not bound products of changing nonnormal matrices.

For a proposed projected update P'=Proj((1-eta lambda)P+eta pre post^T), take Frobenius projection onto a closed ball of radius q, and 0 < eta lambda < 2. Projection is nonexpansive. If the outer product has Lipschitz constants a,bP in N,P, the joint differences in Euclidean and Frobenius norms are bounded componentwise by the positive comparison matrix with rows (q,sqrt(54)) and (eta a, abs(1-eta lambda)+eta bP) for common bias. Add the corresponding bias Lipschitz constants to row one when state dependent. A common positive vector v with B_t v <= r v uniformly for r < 1 proves contraction in the weighted max norm by induction. Without that inequality only boundedness follows. A norm estimate must include a certified error upper bound. This sufficient condition is not a measured contraction claim for the live system.

Measure weight changes at each boundary. For snapshots W0, Wopt, Whebb, Wema, the actual increments telescope to Wema-W0. Record projected Whebb-Wopt separately from intended eta(pre post^T-lambda P). Never assign the whole displacement to Hebbian updates. This experiment freezes base weights. The request-local fast matrix uses the existing normalized update once after the loop. Scores and swaps commit zero. The archive distribution and entropy are features, not a causal proof of novelty. MEASURED requires fresh device evidence, DERIVED covers engine and harmonic features, SIMULATED covers Rigetti, RECORDED covers stored IBM outcomes, RECORDED-derived covers resparks. No such inputs are synthesized here.
