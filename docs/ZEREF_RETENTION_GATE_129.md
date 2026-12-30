# C129 · What survives the next 5,120 writes?

Cory Shane Davis · Cosmic Synapse Theory · BEAST BOX / Zeref · owner-only shadow experiment

The new weights are a separate, compiled associative layer. They operate on native token embeddings, then use the existing 46-block Engine, Hebbian read, typed phase operator and tied head. An intact two-token name is a very strong cue. The tests measure recall of authorized associations from that cue. They cannot establish general independent recollection, coherent chat or consciousness.

## Experimental boundary

- Backend inspected at 2fdcb563d06e9cf1a66d138b36d1a47cdf2348f1. Public checkpoint 3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37, step 59,504, cycle 129, run 52603492395. No routing, persistent state, economic infrastructure or guest changes. Paid hosts remain off. No hardware call.
- Historical #1627 used a frozen external text index, 56/96 first tokens initially and 54/96 after interference. Its native controls were 0/96. #1628 used explicit support states, 22/48 complete versus 1/48 prefill and 24/48 on the second panel. Their denominators and protocols stay separate. The #1630–1640 tradeoff motivated the additional parameter space and the independent language measurements.
- A raw product of centered embeddings at width 512 failed the conditioning test before decoding. Worst absolute correlations by seed were approximately .961, .528 and .632. With the Fourier map below they dropped to .128, .132 and .118. This is a design correction on support geometries, not a general property of random features.
- Seed 82711 is development. In v1, pointing toward the largest possible target score on a spherical cap still lost to a common competing token. The first original panel gave **0/96** first and complete even with positive average target-versus-foil lift. The v1 raw rows are retained. v2 changes only the post vector construction and uses a two-token decision horizon for all arms. A correct answer must emit one target token and then EOS. Any other prefix fails irrevocably. A truncated failure is a verbatim prefix. The pilot allowed eight tokens.
- Seeds 82721 and 82727 are evaluation, 96 original associations, 96 paired untaught names and 32 later additions per seed. All queries use forms disjoint from the exposure. The same name and answer must appear in the authorized binding. They never enter the unrelated optimizer. The two external support controls fit their separate diagnostic values only on authorized exposures. No claim of absence from historical pretraining. Identity, answer and template separation concerns this experiment. The delayed form adds intervening text, not elapsed real time.
- Greedy scoring has no teacher, device, live conditioning, search or external answer injection. Native v2 only reads a dense projector and a dense map. The two reference arms intentionally use a text index. Neither gets new rows. The bare arm has no additional memory. No scoring measurement controls ongoing growth.

## Gate and invariants

Let l=.9, L=.9995 and eta=1-l. Start with the proposed entropy-only sigmoid. At a fixed recorded distribution its output is constant, even when a synapse fills. A positive floor then writes on conflicts and a zero floor cannot guarantee one-shot consolidation. Replace its odds by a bounded quadratic decision.

Only an authorized owner binding can deliver a unit impulse in its own factor coordinate. Pre is the dual lifted name, post contains the two normalized phase keys and two unit value directions divided by two. Each coordinate follows exactly

    e' = l e + u                |u| <= 1
    f' = l f + eta e
    s' = L s + alpha g e       read = f + s

Use old e, including on the first exposure. On this nonnegative stream let c=clip(s,0,1). Define novelty 1-c, error 1 minus the mean correct-token probability over the two support phases, magnitude (1-l)e, interference I=max(c, absolute cosine with the other active identity, or zero when idle). Self overlap is zeroed. K counts unrelated optimizer events, one per tick following initial settling. The current interference input measures overlap, not K itself. H is binary Shannon entropy in bits of the recorded scan chunk, computed from 65,334 ones in 131,072 bits. Energy is the archived measured HER54 scalar, rejected outside [0,1]. H and energy are zero for the missing signal. Entropy measures bit balance, not unpredictability or quantum advantage.

Let A be the equal mean of novelty, error, magnitude, H and energy. Equal weights follow permutation symmetry and unit total. Set B=1-I. Solve the one-step program on [0,B]

    maximize  B A g - g²/2 - (B-g)²/2
    g* = B(1+A)/2.

The penalties symmetrically charge overwrite and missed learning in normalized units. Second derivative -2 proves uniqueness. The utility gap at any feasible g is (g-g*)². This is exact for a surrogate only. For the alternative equal-weight behavioral objective J = clipped retained fraction - clipped positive NLL drift - (1 - new exact rate), each term in [0,1], an upper bound on regret is 1-J. No global optimality or causal superiority over simpler gates follows. In particular clipping makes high enough slow gains indistinguishable. Correct versus shuffled signals test sensitivity, not necessity.

The shadow heartbeat uses P equal to one cyclic permutation and b equal to the first 54 archived bus entries. Thus rho(P)=||P||₂=||P||∞=1, sin is 1-Lipschitz and |N_i|<=1. Spectral radius alone would not prove contraction. Each update appends state digest, credit and optimizer reference in one linked row. This is an isolated replay rooted in a recorded frame, not the live owner chain. All 62 slots also enter Engine support capture in original order. Slots 0–11 are senses, 12–17 HER, 18–29 Rigetti simulated respark, 30–41 derivative, 42–53 IBM recorded-derived and 54–61 time. The missing arm has an empty mask. Freshness is checked against the capture clock only. One public frame is reused. The header commits its mask, block ages, energy, entropy, checkpoint, post digest and per-binding prediction errors. Archived source [Onyxx at tick 2222](https://github.com/NavisWORLD/NavisWORLD/blob/b92472df3542cd3fe7335518368edc396ef26e3c/zeref/onyxx-meta.json).

For finite initial states let E=max(|e0|,1/(1-l)). Geometric sums give

    |e_t| <= E
    |f_t| <= l^t |f0| + eta E (1-l^t)/(1-l)
    |s_t| <= L^t |s0| + alpha G E (1-L^t)/(1-L),  G=sup g <=1.

From zero these are 10, 10, and at most 1,091,907 respectively. The loose slow bound is a stability certificate, not a good numerical operating point. The one-impulse bound is alpha/(1-l). With normalized evidence fixed the gate has partial slopes at most .1 per evidence coordinate and 1 in I. Along (e,s) its absolute increment is at most .01|de|+1.1|ds|. Thus the fast row has Lipschitz sum l+eta and the slow row is bounded by L+alpha(1+1.11E) in max norm. The system is bounded by comparison, not globally contractive. Hard admission is discontinuous, and hashing has no asserted continuous metric. Matrix norms are bounded by the dual cutoff below. The diagnostic state does not feed unconstrained recurrent gains.

## Retention, capacity and the opposite pressure

For a scalar trace, after K events, with d_j signed cross-talk and C_j=alpha g_j e_j, the linear slow margin is

    S_K = L^K S_0 + sum_{j=0}^{K-1} L^(K-1-j) (C_j - d_j).

The fast term is the same sum with l and eta e. For an effective linear margin a sufficient pair of conditions is discounted adverse interference minus credit (including any lost fast contribution) <= (L^640-.5) S0 at 640 and strictly < L^5120 S0 at 5120, for positive initial slow margin with negligible fast term. More generally require f_K+S_K >= .5(f0+S0) and >0 at 5120. No finite gate guarantees this against an unbounded adversary. L^640=.72609093 and L^5120=.07725526. The half-life requirement alone needs L>=.99891754. The original decay therefore suffices for an isolated slow trace. A fast-only unit impulse leaves eta K l^(K-1) after K additional ticks, below 4e-28 at 640. An initial large fast component can make a raw ratio fail.

We need full read strength through horizon T=96+1/(1-l)+5120=5226. A fresh correct write has e=1 at first credit, s=0, I<=.5 by the coherence check. Hence g>=.25. Choose the smallest conservative gain for this floor and the entire horizon, alpha=4/L^T=54.5953016647. Then s>=alpha g L^T>=1 even ignoring all later positive credit. This closes the gate while consolidated, and a novel coordinate opens independently. The phase gain clips f+s to 1. It does not repeatedly reinforce high-confidence entries. This large gain is in normalized rank-one coordinates only. It would be unsafe to transfer directly to the existing Oja optimizer. This guarantee ends at the horizon and does not protect repeated conflicting labels for the same identity.

Let X contain normalized lifted two-token spans, D=(XXᵀ)^(-1)X. Use fixed Gaussian projections of centered unit embeddings followed by cos(sqrt(d) times their sum), normalized to unit length. sqrt(d) resolves angular changes on the 1/sqrt(d) coordinate scale. For 128 requested bindings choose width w=8×128=1024, the next doubling after the failed 512 design with a simultaneous feature change. This is a measured construction, not a minimum. The random seed equals w. Reject deficient designs unless sigma_min(X)>.5, bounding ||D||₂ below 2. Store P_X=DᵀX and W=Dᵀ diag(f+s) post. XW recovers the intended rows exactly in real arithmetic. Recompiling with additional authorized rows preserves those equations. Building it requires the exposure archive. Decoding never reads that archive. Admit exactly one adjacent pair with x P_X xᵀ>.5, the midpoint between ideal orthogonal and in-span energies. Reject none or multiple. A name match is a cue, not evidence of semantic transfer.

A raw linear read on N54 alone has rank <=54, on cond62 alone <=62, and on their concatenation <=116, with a repeated frame supplying still less. Neither is the full model. For m independent labels with p=4×256 output coordinates, a linear weight budget of S scalars has rank capacity at most min(w,floor(S/p)) for arbitrary prescribed rows, charging the projector separately. For fixed w=1024, W costs 1,048,576 scalars and the projector another 1,048,576, 8 MiB total in float32. A sufficient worst-case coherence certificate is (m-1)mu<.75 by Gershgorin. The actual singular-value test is sharper. Verified rank 96 then 128 establishes interpolation, not 1,024 successful names. For a positive decoded margin threshold b, count only rows with both target gaps >=b after perturbation. Rank alone supplies no such count. No proof that the original system ran out of capacity follows.

## Tied-head correction and observable margin

For support unit hidden state h, target y, and rows c_j of the tied embedding times RMSNorm scale, maximize min over j≠y of (c_y-c_j)·(h+v) for ||v||₂<=.5. RMS normalization multiplies all scores by a common positive factor, so this objective certifies the winning sign. v1 maximized only the target. In v2 any competing convex average q gives an upper bound (c_y-q)·h + .5||c_y-q||. Its maximizing v points along c_y-q. The worst actual competitor supplies a feasible lower bound and a Frank–Wolfe update of q with step 2/(t+2). Initialize uniformly over rivals. Budget sqrt(vocabulary)=64 rounds, a finite compute choice. Retain the best feasible direction. Store achieved lower and dual upper bounds for every phase, so approximation error is certified without assuming convergence. No optimizer step on scored prompts. Phase softmax uses #1628 temperature .05 and the current hidden state at each generated token. Relative displacement is always bounded by half its norm.

The reported M(K) is the mean target-minus-foil first-token logit difference on taught names minus the same contrast on paired controls, foil index i XOR 1. It is distinct from S_K and the worst-rival support objective. Define epsilon_K as the mean absolute change in paired contrasts. By triangle inequality M(K)>=M(0)-epsilon_K. Thus epsilon_640<=M(0)/2 and epsilon_5120<M(0) suffice. This is a measured certificate for these prompts. Exact dual interpolation cancels cross-talk only on admitted keys. Wash perturbs the downstream phase and logits. An alternate proof uses the first-token change of hidden state u after phase. The contrast is Lipschitz with constant ||c_y-c_foil||/sqrt(1e-6) globally, and a tighter denominator sqrt(1e-6+min_segment ||u||²/256) along each path. Sum the two bounds for each matched pair. Positive foil contrast alone never proves a generation win.

The wash is 5,120 real projected AdamW steps on a disposable 32-channel Hebbian output delta using 32 unrelated digit examples cyclically. It is not full-base training or 5,120 unique lessons. The radius R=min(40,||base||F/sqrt(5120)) keeps the sum of squared relative displacements over the horizon <=1 up to floating-point rounding. The AdamW proposal uses .015 and zero weight decay, a stress condition, not a fitted gate constant. Old rows see zero cross-coordinate drift under the dual solve. Novel post directions receive full-scale reads one credit tick after admission, subject to conditioning. Zero projection delta plus the expanded full-rank map witnesses a nonempty intersection of the old and new interpolation constraints and the trust ball. No guarantee of a nonempty intersection with arbitrary chat targets.

For a rejected chat cue, change before normalization is bounded by sigmoid(gate_logit) R ||r|| for pre-projection activation r. NLL is 2-Lipschitz in logit infinity norm, giving the same segment bound with twice the maximum row norm. A false admission adds up to .5||h|| hidden perturbation. The stricter empirical language test is no NLL increase from frozen and separately the requested absolute 3.431592. All general prompts must reject the new read before reusing bare outputs. This checks prompt selection, not future dialogue safety.

## Reproduction and audit

Run `python scripts/zeref_gate129_audit.py` from the repository root with Python 3.12. It reads the lossless gzip JSON in [the evidence directory](../evidence/zeref-retention-gate-v1/), validates 47,034 chained ticks and 5,120 shared optimizer references, and compares the reconstructed summary with aggregate.json. No private key, remote service, torch install or checkpoint is needed for that audit. It verifies the statistics and internal links, not a cryptographic attestation of the origin of predictions. The unit suite also exercises the legacy interface.

For a fresh run set CK to the accepted checkpoint directory, REF to the pinned Pages docs/zeref-brain directory at 471d1cebe48609433961cf3902451a806839ea14 and OUT to a new directory. CPU measurements used Python 3.12, torch 2.8, tokenizers 0.21.4, float32 Engine and float64 traces. Library versions can affect close greedy decisions. The archive contains weight digests, not an installable model. Retain the original checkpoint and work directory separately before considering any future migration. A migration would need an independently verified owner archive and rollback rehearsal.

```bash
export PYTHONPATH=".:models:scripts"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m scripts.zeref_gate129 "$CK" "$OUT"
python -m scripts.zeref_gate129_wash "$CK" "$OUT"
python -m scripts.zeref_gate129_native "$CK" "$OUT"
python -m scripts.zeref_gate129_score "$CK" "$OUT" --pilot
python -m scripts.zeref_gate129_refine "$CK" "$OUT"
python -m scripts.zeref_gate129_score "$CK" "$OUT"
python -m scripts.zeref_gate129_chat "$CK" "$OUT"
python -m scripts.zeref_gate129_focus "$CK" "$OUT"
python -m scripts.zeref_gate129_parity "$CK" "$REF" "$OUT"
python -m scripts.zeref_gate129_pack "$OUT" "$OUT/replay"
```

Each plan has old rows 0–95, matched untaught controls 96–191 and additions 192–223. Synthetic control support strings are unused. Per-form rows contain index, arm, K, emitted non-EOS IDs, verbatim text, EOS flag, target logit, foil logit and optional peak projection. Scoring never supplies a target token to generation. Shared prefixes reuse the Engine model's cache across arms. The only weight difference is after the cached computation. A direct Engine.complete sample checks each form, stage and seed. The memory phase advances at every actual token. Prompt power checks on all reference items verify that no native read is admitted for those prompts.

Tick rows contain tick, impulse index or -1, N digest, max absolute state, eligibility norm, total gated credit, fast norm, slow norm, mean interference, mean novelty, mean gate, optimizer digest or null, chain head. The v2 receipt links the original scalar trajectories to the revised immutable post factors. All fixed inputs are in the header or pinned source frame. optimizer rows contain K, unrelated example index, loss, delta norm and delta digest. The frame is held constant during replay. New exposures share the first 32 unrelated optimizer ticks. The chat set uses the repository's reply_ok and game-protocol filters. The separate copy set uses exact stripped numeric replies. Parity compares a fresh native replay against archived ONNX-equal tokens. It does not re-execute ONNX or the live growing guest endpoint.

Paired intervals use a two-sided 95% Hoeffding bound for independent item differences in [-1,1]. P values use a two-sided exact discordant-pair sign test. These are conditional item-level diagnostics. Shared weights and one replay stream limit independent replication. Do not pool prompt variants as extra trials or interpret these as seed-population intervals. The primary endpoint is complete original responses at K=5120. Other comparisons are exploratory. The aggregate includes per-seed values and both first-token and exact-response contrasts.
## Results on the two evaluation seeds

Each cell gives complete / first / paired complete control counts out of 192. Additions are complete out of 64 at K=5120. M is the paired logit contrast. Confidence limits and p values refer to exact response differences at K=5120.

| Arm | Prompt | K=0 | K=640 | K=5120 | Additions | M0 | M640 | M5120 | Ratio | 95% lower | p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| native | original | 182 / 182 / 0 | 182 / 182 / 0 | 182 / 182 / 0 | 61 | 8.259999 | 8.260168 | 8.260168 | 1.000021 | 0.7519 | 3.263e-55 |
| native | alternate | 178 / 178 / 0 | 178 / 178 / 0 | 178 / 178 / 0 | 62 | 8.001103 | 8.001150 | 8.001150 | 1.000006 | 0.7311 | 5.22e-54 |
| native | paraphrase | 86 / 86 / 0 | 86 / 86 / 0 | 86 / 86 / 0 | 30 | 8.138691 | 8.138660 | 8.138660 | 0.999996 | 0.2519 | 2.585e-26 |
| native | delayed | 127 / 127 / 0 | 127 / 127 / 0 | 127 / 127 / 0 | 44 | 8.110645 | 8.110691 | 8.110691 | 1.000006 | 0.4654 | 1.175e-38 |
| shuffle | original | 187 / 187 / 0 | 187 / 187 / 0 | 187 / 187 / 0 | 62 | 8.284736 | 8.284911 | 8.284911 | 1.000021 | 0.7779 | 1.02e-56 |
| shuffle | alternate | 180 / 180 / 0 | 180 / 180 / 0 | 180 / 180 / 0 | 62 | 8.025827 | 8.025872 | 8.025872 | 1.000006 | 0.7415 | 1.305e-54 |
| shuffle | paraphrase | 92 / 92 / 0 | 92 / 92 / 0 | 92 / 92 / 0 | 31 | 8.134479 | 8.134449 | 8.134448 | 0.999996 | 0.2831 | 4.039e-28 |
| shuffle | delayed | 124 / 124 / 0 | 124 / 124 / 0 | 124 / 124 / 0 | 45 | 8.105292 | 8.105340 | 8.105340 | 1.000006 | 0.4498 | 9.404e-38 |
| absent | original | 188 / 188 / 0 | 188 / 188 / 0 | 188 / 188 / 0 | 62 | 8.267325 | 8.267500 | 8.267500 | 1.000021 | 0.7831 | 5.098e-57 |
| absent | alternate | 182 / 182 / 0 | 182 / 182 / 0 | 182 / 182 / 0 | 62 | 7.993425 | 7.993471 | 7.993471 | 1.000006 | 0.7519 | 3.263e-55 |
| absent | paraphrase | 101 / 101 / 0 | 101 / 101 / 0 | 101 / 101 / 0 | 32 | 8.149214 | 8.149182 | 8.149182 | 0.999996 | 0.3300 | 7.889e-31 |
| absent | delayed | 129 / 129 / 0 | 129 / 129 / 0 | 129 / 129 / 0 | 45 | 8.102302 | 8.102351 | 8.102351 | 1.000006 | 0.4758 | 2.939e-39 |
| frozen | original | 0 / 129 / 0 | 0 / 129 / 0 | 0 / 129 / 0 | 0 | 7.638666 | 7.638782 | 7.638782 | 1.000015 | -0.1960 | 1 |
| frozen | alternate | 0 / 135 / 0 | 0 / 136 / 0 | 0 / 136 / 0 | 0 | 7.411794 | 7.411846 | 7.411846 | 1.000007 | -0.1960 | 1 |
| frozen | paraphrase | 0 / 38 / 0 | 0 / 38 / 0 | 0 / 38 / 0 | 0 | 7.371463 | 7.371438 | 7.371438 | 0.999997 | -0.1960 | 1 |
| frozen | delayed | 0 / 58 / 0 | 0 / 58 / 0 | 0 / 58 / 0 | 0 | 7.284562 | 7.284588 | 7.284588 | 1.000004 | -0.1960 | 1 |
| explicit | original | 122 / 122 / 0 | 121 / 121 / 0 | 121 / 121 / 0 | 0 | 7.574068 | 7.574182 | 7.574182 | 1.000015 | 0.4342 | 7.523e-37 |
| explicit | alternate | 135 / 135 / 0 | 135 / 135 / 0 | 135 / 135 / 0 | 0 | 7.359722 | 7.359773 | 7.359773 | 1.000007 | 0.5071 | 4.592e-41 |
| explicit | paraphrase | 36 / 36 / 0 | 36 / 36 / 0 | 36 / 36 / 0 | 0 | 7.312553 | 7.312529 | 7.312529 | 0.999997 | -0.0085 | 2.91e-11 |
| explicit | delayed | 58 / 58 / 0 | 58 / 58 / 0 | 58 / 58 / 0 | 0 | 7.229310 | 7.229334 | 7.229334 | 1.000003 | 0.1061 | 6.939e-18 |
| bare | original | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0.082175 | 0.082288 | 0.082288 | 1.001374 | -0.1960 | 1 |
| bare | alternate | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0.048797 | 0.048858 | 0.048858 | 1.001247 | -0.1960 | 1 |
| bare | paraphrase | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0.019308 | 0.019287 | 0.019287 | 0.998884 | -0.1960 | 1 |
| bare | delayed | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0.016818 | 0.016820 | 0.016820 | 1.000155 | -0.1960 | 1 |

| K | Numeric copy /16 | OK /50 | Game leaks | Rude | Chat NLL | Δ frozen | Δ bar |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 49 | 0 | 0 | +3.439531054 | +0.000000000 | +0.007939054 |
| 640 | 1 | 49 | 0 | 0 | +3.439202980 | -0.000328074 | +0.007610980 |
| 5120 | 1 | 49 | 0 | 0 | +3.439202926 | -0.000328128 | +0.007610926 |

The original endpoint had paired p = 3.26265e-55, 95% interval [0.7518915977417453, 1]. Mean absolute paired-contrast changes were 0.0004175 and 0.0004175. The normalized behavioral regret upper bound was 0.046875 on the original form. Maximum certified support optimization gap was 0.029648. The minimum support margin lower bound was 0.019687.

The recorded condition changes logits and some decisions. Its advantage over missing and shuffled conditioning is unproven. A saturated write and stable identity subspace explain why changing the gate alone may have little visible effect. Use a matched constant-credit arm with the same lift and post factors, vary the name surface without changing intent, then measure drift when training actually changes the feature producer. Keep this read owner-only and shadow-only. Do not replace existing controls or gate ongoing growth.

