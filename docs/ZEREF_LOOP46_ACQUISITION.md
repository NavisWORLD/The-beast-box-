# Native loop46 corrective acquisition experiment, cycle 125

Cory Davis / NavisWORLD. Production checkpoint 58,224 remains `c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00`. Release archive SHA-256 `2726d21c8dc4425aeb614260f6947185e3b15cecdf32d97bc85a5b7505defbc0`, independently downloaded and verified. Model weights SHA matches the pin. 23,635,866 original parameters and 229,191 existing shared sidecar parameters. No extra model layer, no new QPU, no Azure change, no production write, and no hosted inference call. The base was frozen except explicitly isolated last-layer, full, and Hebbian-assisted experimental copies. All outputs are native locally generated, not teacher generated.

## Native code and objective

The existing `Route` has a hard fitting path and a counterfactual mode that refuses incoming or outgoing persistent caches. The causal Hebbian recurrence may be computed privately for counterfactual scoring; no counterfactual update is committed. Count one logical canonical recurrence per actual canonical token position. Historical experimental journal keys `committed_writes` count those logical positions, not durable writes. The merged native `Route.writes` and `Route.committed_writes` count only cache-returning writes; non-cached fitting retains no Hebbian cache. `Route.canonical_positions` keeps the logical count separate. The native loop retains its existing four-pass maximum, one shared parameter set, bounded Trinity, hard per-pass active gather, and one downstream Hebbian layer. The recorded active-row count now checks against the sum of selected depths. Cache bytes count unique loop-snapshot backing storage, not full-process peak or total base KV memory.

For a pair A,B and correct answers a,b, let L be summed answer-token negative log likelihood including EOS. M = (L(A,b)+L(B,a)-L(A,a)-L(B,b))/2. A common answer-format preference cancels. P(correct A,a)*P(correct B,b)/(P(swapped A,b)*P(swapped B,a)) = exp(2M). For T > 0 the binding penalty is T softplus((ln9-M)/T), with derivative -sigmoid((ln9-M)/T) w.r.t. M. Minimization pushes the interaction margin up instead of favoring an answer independently of identity. The loss is answer-token CE + alpha times the binding penalty + beta E[K] + gamma hard CE. CE is averaged over supervised tokens, M is a summed sequence NLL contrast, and ponder averages token positions. Alpha ramps only after W_o and the actual soft CE core gradient open. A detached discrete hard choice receives CE through its selected recurrent pass, while soft CE retains gradient to the halting distribution. Beta stays zero until the preregistered dev acquisition measurement opens. No cold dev criterion opened in these runs. No scored test row is optimized.

A frozen-trunk optimization captures actual layer-46 states and calls the identical native loop, Hebbian and tied output head. Full native and cached tail logits were checked exactly at zero initialization. The selected dev-budgeted sidecar was also replayed through the actual full native Route on all 16 held-out prompts, reproducing the same histogram and NLL exactly. This is not a browser or production rollout.

## Important identification limit

A random answer assigned to a wholly new identity, never exposed through training or any other source, is statistically unidentifiable. The requested prohibition on training any scored identities, answers or prompts is honored. The cold dev/test pairs are negative controls, not a claimed taught-recollection experiment. Assigning a randomized label to one arm does not make it taught. A separate single-prompt support-fact transfer probe is report-only, and training-identity diagnostics are explicitly not held-out scores. The first pilot has eight family tags; its two-hop tag is a destination-format probe, not a genuine two-hop chain. The later v2 protocol contains explicit two-hop training chains and closer similar identities. No test mapping is used to decide optimizer updates. Demonstrating independent memory of new random mappings would require a separately authorized exposure protocol with untrained query forms, not a hidden violation of the holdout.

## Optimizer root cause and correction

The initial SGD corrective run accepted 128 paired teaching and 640 unrelated updates, train-only margin 0.196232, cold exact 0, and dev-selected hard depth still four. A later AdamW guard-backtracking dose sweep reached train-only margin 2.348352 but only accepted 31/512 attempts: the bound saturated at 0.99999896, so further backtracking could not move inside the envelope. Preserve the failed result as evidence, not a success receipt.

The new projected optimizer keeps the unchanged conservative coupled guard of 0.999999 and projects recurrence proposals to an interior target 0.95. Let B=I+W_hh and U,R,V be the existing cross/state matrices. If the proposed nonnegative comparison bound is q and r=min(1,0.95/q), scale B,U,R,V by r, leaving unrelated output/head tensors alone. Each nonnegative term in the comparison matrix scales by r or r^2, so q_new <= r*q, up to floating tolerance. No gate relaxation. Finite and spectral checks still execute; irrecoverable proposals roll back. Receipts report proposal bound, scale, actual accepted/rejected status and resulting bound. No base trajectory is rewritten.

| Train-only dose | Margin, nats | Answer NLL | Complete teacher-forced argmax | Actual J histogram |
|---:|---:|---:|---:|---|
| 1 | 0.282659 | 2.699566 | 0/16 | 0,396,358,16 |
| 4 | 2.784184 | 2.190110 | 0/16 | 0,20,62,688 |
| 16 | 7.102834 | 0.764651 | 4/16 | 0,12,10,748 |
| 64 | 10.021193 | 0.145509 | 14/16 | 10,38,2,720 |

All 512/512 projected attempts accepted. Maximum receipted bound 0.9500000638, below the original guard. Pair-code acquisition on the fitted examples is demonstrated as a likelihood and teacher-forced token result only, not free generation on unseen identities. The guard-backtracking run and projected rerun used the same training-only seed; the test split was never opened in either dose sweep. These are small pilots, not a claim of a general training solution.

A fully persisted repeat of the projected training reproduced each dose metric exactly, then generated native free replies from the saved sidecar. All 512/512 teaching and 640/640 unrelated optimizer updates were accepted. Both sidecar SHA-256 values and all 96 verbatim replies are audited. Results on training identities (not heldout identities):

| Prompt form | Immediate exact | After 640 unrelated updates |
|---|---:|---:|
| Original lesson form | 14/16 (87.5%) | 0/16 |
| Alternate direct question | 1/16 (6.25%) | 0/16 |
| Paraphrase | 0/16 | 0/16 |

This proves original-form acquisition, not invariant selective identity binding or retention: the learned association is prompt-sensitive and was lost after interference. The next corrective target is train-only multi-form augmentation and consolidation/replay with no scored identities, answers or prompts. The experiment is not a graduation or growth blocker. The exact independent random heldout mappings were still never exposed.

## Hard depth and compute controls

The independently fitted ordinary (229,054 params, 0.06% fewer), fixed1/2/4, adaptive, CE-only, AdamW, and synthetic-conditioned arms use a single new split, with each arm fitted from its own initialization before test unlock. At dev NLL-selected tau the adaptive model ran all four passes. Held-out NLL: bypass 4.502358, ordinary 4.362630, fixed1 4.347808, fixed2 4.320151, fixed4 4.294384, adaptive 4.291407, CE-only 4.274052, AdamW 4.022623. The raw `comparative_claim` field denotes an observed lower NLL at equal four-pass cost, not useful adaptive depth or statistical significance. Correct/shuffled/zero simulated cond62 tied exactly at NLL 4.303878 and depth four in that trial.

The separate preregistered dev-budget trial targets two actual passes, with tau chosen only on dev. Correct, shuffled and zero all selected tau=0.3. Synthetic slot 12 is a diagnostic value, not a fresh device measurement or an actual HER54 receipt; all three arms keep the real base activations identical and change the halting input only. On the unseen test split:

| Halting input | NLL | Mean executed J | J=1,2,3,4 | Added dense MACs/token |
|---|---:|---:|---|---:|
| Correct | 2.912990916 | 2.068724 | 246,238,163,66 | 331289.286 |
| Shuffled | 2.913226031 | 2.082749 | 238,241,171,63 | 332646.691 |
| Zero | 2.913028593 | 2.078541 | 237,245,169,62 | 332239.470 |
| Fixed2, same weights diagnostic | 2.908129374 | 2 | 0,713,0,0 | 324638 |

This is actual variable executed depth, not selecting after four computations. On frozen layer46 activations the correct arm used approximately 36.07% fewer **added loop dense MACs** than four passes (518204); do not claim the same reduction for the 46-layer total, full latency or energy. Native full Route replay replicated the exact 713-position histogram and NLL. Real CPU measurements are in the raw rows; cached-tail latency is not end-to-end phone latency. The synthetic conditional effect was directionally correct and within the preregistered 0.05 mean-pass tolerance, but tiny (0.000235 nats versus shuffled, 0.000038 versus zero), not independently significant, and the same-weight fixed2 diagnostic had lower NLL. No useful live cond62 advantage or compute-matched trained superiority is established. The earlier raw `condition_useful` field means that literal directional pilot inequality only.

The next independent split repeats training with the interior projection and independently fits fixed2 on the exact same training pairs. The adaptive grid again chose .3, but achieved mean J=3.308123 on test (histogram 156,13,0,545), NLL 4.622361. Correct/shuffled/zero were identical. Independently fitted fixed2 scored NLL 4.434054 at J=2; this was not matched because the grid was too coarse. The prior synthetic effect did not replicate. Both adaptive and fixed2 accepted their full training attempts; inspect the raw audit.

The grid failure motivated an exact development CDF budget calibration, not test tuning. For each dev token J=1+sum_{k<4} 1[F_k<tau]. Sort the three cumulative masses for all dev positions. All achievable average depths follow from threshold intervals between unique boundaries; ties are kept together. Pick the nearest predeclared mean budget, then check actual hard execution on dev and freeze tau before a new untouched split. On that new split, using frozen projected weights, all three variants hit exactly 2.0 on dev with thresholds approximately .00596-.00599. Held-out correct mean J=2.036415, NLL 4.518079, histogram 434,17,66,197. Shuffled mean 2.039216, NLL 4.519007; zero mean 2.037815, NLL 4.518284. Same-weight fixed2 NLL 4.495144 remains better. Thus calibrated adaptive compute is repeatable, but the synthetic condition effect is small/inconsistent, and useful performance superiority at matched compute is still unproven.

## Bottleneck and actual words

The one-dose separate native arms compare frozen base, rank-32 active output columns, last block, fully tunable copy, Hebbian-assisted copy and token-normalized margin. The full and last-layer arms have actual nonzero measured base parameter deltas; the production base is untouched. The same test split includes alternate identity spacing and prefix position; answer-token overlap is stratified, not a fully randomized causal factorial. Full tables and actual six independently fitted arms, eight updates per arm are in the bottleneck receipt. No training on any test identity, answer or prompt. No claim of exhaustive capacity or optimizer hyperparameter search.

The full native budget replay generated all 16 held-out direct replies verbatim: 0/16 exact. Existing 12 copy fixture probes score 1/12 bypass and 1/12 native loop, existing dictionary scorer 0/2 admitted and 0/2 shelf controls in both. The admitted label does not establish retained training exposure. Eight local door diagnostic prompts in both arms used existing scorer and verbatim text; rude/unsafe checks passed but identity, sensing, recall, topic and question-back checks did not all pass. This is not a stable-pin graduation run. Teacher-style fixture context used only for the copy diagnostic is not teacher inference, retrieved data or a measured sensor event. No real device, browser, ONNX, Pages or physical phone execution proof.

## Receipts and reproducibility

The archived JSONL journals are compressed without editing raw rows. Every chain is verified from its locked plan and exact terminal head. The primary pilot audit recomputes trial counts, scores, reply hashes, pairing, margins, and selected sidecar hashes. Native replay independently regenerated the full native path, then audited existing copy, dictionary and door scorers. Additional audits verify plan, hash chain, per-arm dose completeness, guard and committed/counterfactual accounting. They do not imply independent weight regeneration for every run. Experimental weights are local disposable artifacts, not published production checkpoint replacements; no binary is included in this PR. Historical experiments used the prior backtracking projection or depth-only counters where noted, the final source adds interior projection and explicit active-row counters. All held-out evidence is excluded from training input.

See `evidence/zeref-loop46-acquisition-125/README.md` for exact commands, custody and run inventory. 47 local focused tests passed after the final calibration test and integrity anchor fetch. The full local run encountered six sandbox-specific private-feature/doctor errors and one missing shallow-clone integrity anchor, which passed after fetching the required anchors. No privacy guard or test was altered to remove those failures. Actual GitHub CI remains the authoritative merge board.

## Verdict

Binding math implemented and tested: yes. Selective acquisition: original-form training-identity free generation 14/16, but alternate direct 1/16, paraphrase 0/16 and delayed 0/16; criterion as a whole not demonstrated. Independent held-out exact acquisition not demonstrated. Hard stopping implemented and tested: yes. Adaptive compute: actual held-out native execution demonstrated; useful generalization at matched compute not proven. Independent recollection: unproven, and cold randomized labels without exposure cannot establish it. Live routing earned: no, production unchanged and the normal technical promotion/export/placement board still governs. No consciousness or wakefulness claim.
