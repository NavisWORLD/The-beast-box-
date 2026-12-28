# Zeref at layer 46 | Proof, implementation and recall test

Cory Davis, NavisWORLD · BEAST BOX · Cycle 125 · December 27, 2026

BEAST BOX is the environment. Zeref is the beast and the only speaker. Onyxx measures and mirrors. This change adds one native PyTorch boundary to the existing model. The default path bypasses it. The public pin, ONNX export, production training, teachers, oscillator and external services are unchanged.

**Evidence.** The [public pin](../apps/beastbox-cloud/lib/rawrphos-public-pin.json), [export](../evidence/zeref-browser-brain-001/manifest.json) and [round](https://github.com/NavisWORLD/The-beast-box-/actions/runs/52181040349) identify checkpoint `c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00`. Candidate 0 comes from artifact 18006952492. The public counter is 57,904 + 320 planned = 58,224. Recovery metadata on the same hash says 57,904 + 310 applied = 58,214. The round report in artifact 18008261583 records ten skips. Never infer dose from the public counter.

The 23,635,866 parameter checkpoint has 46 layers, four heads of width 64, token width $d=256$, Trinity width $r=54$, Hebbian width $n=32$, and input width $a=62$. The additive readout uses $o=1$ for Omega. This is an implementation choice. [PR 1561](https://github.com/NavisWORLD/The-beast-box-/pull/1561) is the pure Python shadow reference. No published pin is replaced.

## 1. The distribution

For $K=4$, take the **unclipped** token residual $h_0$ and bounded Trinity state $s_0$ immediately after the final block. Put $B=I+W_{hh}, U=W_{hs}, R=W_{sh}, V=W_{ss}$. The exact [shared recurrence](../beastbox/zeref_loop46.py) is

$$
\begin{aligned}
x_k&=h_{k-1}+Ah_0+e_k\\
h_k&=\tanh(Bx_k+Us_{k-1}+b_h)\\
s_k&=\tanh(Rh_k+Vs_{k-1}+b_s)\\
\Omega_k&=\tanh(W_{oh}h_k+W_{os}s_k+b_o)\\
f_k&=[h_k/\sqrt{\|h_k\|^2/d+10^{-8}},s_k,\Omega_k,M c]\\
z_k&=w^\top f_k+b,\qquad\lambda_k=\sigma(z_k).
\end{aligned}
$$

$M$ is diagonal with the Boolean presence mask. Set $S_0=1$ and $S_k=S_{k-1}(1-\lambda_k)$. For $k<K$, $p_k=S_{k-1}-S_k$. The terminal mass $p_K=S_{K-1}$ consumes the entire tail. Therefore $\sum_{k=1}^K p_k=1-S_{K-1}+S_{K-1}=1$ and every mass is nonnegative. The fourth logit has no influence. This identity is exact over reals. The implementation checks floating-point mass.

## 2. Depth and stopping

Each integer $k$ counts once at each level $1,\ldots,k$. Reversing this finite sum gives

$$
E=\sum_k k p_k=\sum_{i=1}^K\sum_{k=i}^K p_k
=1+\sum_{i=2}^K\prod_{j<i}(1-\lambda_j),\qquad 1\le E\le K.
$$

At inference $J=\min(\{k<K:1-S_k\ge\tau\}\cup\{K\})$. For zero logits the distribution is $(1/2,1/4,1/8,1/8)$, $E=15/8$, and cumulative mass through pass three is $7/8<.99$. Thus $J=4$. Training executes all four. A hard run folds unused probability into its last executed pass. Use the full soft run to measure $E$ and the executed counter to bill inference.

## 3. Derivative

Differentiation term by term gives, including endpoint hazards,

$$
\frac{\partial E}{\partial\lambda_m}=-D_m,\qquad
D_m=\sum_{i=m+1}^{K}\prod_{\substack{j<i\\j\ne m}}(1-\lambda_j)\ge0 .
$$

An empty sum is zero. At initialization $D=(1.75,.75,.25,0)$ and $\partial E/\partial b=-.6875$. No division by a survival probability is required.

## 4. Exact bypass

Write $d_k=h_k-h_0$, $u=\sum p_k d_k$. For training return $(h_0+W_o u,\sum p_k s_k,\sum p_k\Omega_k)$. For inference replace the three mixtures with $d_J,s_J,\Omega_J$. Finite inputs and $W_o=0$ give $h_{\rm out}=h_0$ for every fixed $h_0$, regardless of the recurrence and halting. This says nothing about the dependence of the original $h_0$ on its own condition. The other two outputs may move. They are observations only. Only the token stream enters the existing Hebbian module. Thus with identical cache, inputs and decoding, induction gives identical fast weights and logits. Shadow returns the original tensor directly. A nonfinite value aborts.

## 5. Exact gradient paths

Use column vectors, $g=\nabla_{h_{\rm out}}\ell$ including future losses through the causal memory, $q=W_o^\top g$, and $F=\ell+\beta E$ per token. For $m<K$ define the conditional residual after surviving $m$,

$$
\bar d_{>m}=\sum_{k=m+1}^K d_k
\left(\prod_{m<j<k}(1-\lambda_j)\right)
\begin{cases}\lambda_k&k<K\\1&k=K.\end{cases}
$$

The mixture from $m$ onward is $S_{m-1}[\lambda_m d_m+(1-\lambda_m)\bar d_{>m}]$. Therefore

$$
\begin{aligned}
\nabla_{W_o} F &=g u^\top\\
a_m=\partial_{\lambda_m} F &=S_{m-1}q^\top(d_m-\bar d_{>m})-\beta D_m\\
t_m=\partial_{z_m}F &= a_m\lambda_m(1-\lambda_m),\quad t_K=0\\
\nabla_w F&=\sum_m t_m f_m,\qquad \partial_b F=\sum_m t_m .
\end{aligned}
$$

Aggregate these per the loss reductions. In the trial CE averages answer tokens including EOS. Ponder averages all input positions. Apply those separate normalizers before comparing magnitudes.

For $y_k=(h_k,s_k,\Omega_k)$, $J_k=\partial y_k/\partial y_{k-1}$ with $h_0$ injection held fixed and $H$ the hidden selector, set the future term at $K$ to zero. Backpropagation gives

$$
\begin{aligned}
r_k &= p_k H^\top q + t_k(\partial_{y_k} f_k)^\top w+J_{k+1}^\top r_{k+1}\\
v_k &= (\partial_{x_k} L)^\top r_k\\
\nabla_{\theta_L} F&=\sum_k (\partial_{\theta_L} L_k)^\top r_k\\
\nabla_A F &=\sum_k v_k h_0^\top,\qquad \nabla_{e_k} F=v_k\\
\nabla_c^{\rm halt} F&=M w_c\sum_k t_k .
\end{aligned}
$$

Here the derivative of RMS normalization is $I/r_h-hh^\top/(d r_h^3)$ for $r_h=\sqrt{h^\top h/d+10^{-8}}$. To obtain the total condition gradient add the existing base paths $(\partial_c h_0)^\top\nabla_{h_0}F+(\partial_c s_0)^\top\nabla_{s_0}F$ with downstream cache terms included. The sidecar argument alone never cancels the base gradient.

At $W_o=0,\beta=0$ only $g u^\top$ can be nonzero among new parameters. The direct gradient to $h_0$ is $g$. After one nonzero SGD step $W_o=-\eta\sum g u^\top$ up to clipping and averaging. This opens the potential LM path to $L,A,e$ and hazards. It cannot guarantee a nonzero update for each tensor. Orthogonality, identical passes, saturation and cancellation can still give zeros. With $w=0$, the direct $c$ path stays closed until $w_c$ changes. With $U=0$ and zero state-head weights, state-only parameters wait for a coupling. With both Omega readout and its head slice exactly zero, that bilinear pair stays dormant under pure SGD. Initialize one factor small in a separately declared experiment to train that path. With all masks zero, $w_c$ has zero data gradient throughout this trial.

## 6. Early collapse

Let $G_m=S_{m-1} q^\top(d_m-\bar d_{>m})$. For an independently optimized nonsaturated logit, descent increases halting when $\beta D_m>G_m$. The threshold is $G_m/D_m$ where $D_m>0$. When $G_m<0$ the LM already favors earlier stopping. At zero output gain any positive beta pushes the first independent logit upward. A local sign alone does not imply collapse.

For a shared head, with $u_1=\nabla_\theta z_1$ and preconditioner $P$ fixed for the step, use $A_1=u_1^\top P\nabla\ell$, $B_1=-u_1^\top P\nabla E$. Then $\Delta z_1=\eta(\beta B_1-A_1)+O(\eta^2)$. This is exact for a linear head with features frozen and SGD. If $B_1>0$, pressure dominates at $\beta>A_1/B_1$. If $B_1\le0$ use the signed expression. Hard depth collapses for a token **iff** its first logit reaches $\log(\tau/(1-\tau))=\log99$ for $\tau=.99$. Before opening this requires some partial sum of actual logit changes reaching $\log99-z_1(0)$. Soft $E=1$ requires $\lambda_1=1$, impossible for finite real logits. Always record the fraction with $J=1$.

The implemented opening time $t_*$ is the first pre-update step with $\|W_o\|_F>10^{-8}$ and $\|\nabla_{\rm core}\ell\|_2>10^{-10}$ measured before clipping, excluding the head and output. Chosen schedule $\beta(t)=0$ until that step, then $.001\min(1,(t-t_*)/100)$. A fixed detached prior $\lambda=.5$ is supported for warm start. Release it after opening. This removes pre-opening pressure. It does not guarantee later depth.

## 7. Bounds and spectral certificate

For all finite arguments, sine and tanh have absolute value and absolute derivative at most one. By induction $|N_i(t+1)|\le1$ for $N(t+1)=\sin(PN(t)+b(t))$. This bounds amplitude independently of $\rho(P)$. It does not prove contraction. Each updated $h,s,\Omega$ and every convex mixture of these updates lies componentwise in $[-1,1]$. The incoming token residual need not. The correct projected bound is

$$
\|h_{\rm out}\|_2\le\|h_0\|_2+\|W_o\|_2(\sqrt d+\|h_0\|_2).
$$

For two trajectories with identical injection, let $b,u,r,v$ upper-bound the spectral norms of $B,U,R,V$ respectively. Their pair of differences in Euclidean norm is bounded componentwise by the previous pair multiplied by

$$
C=\begin{pmatrix}b&u\\rb&ru+v\end{pmatrix}.
$$

The first row follows from the hidden update. Substitution into the Trinity update gives the second. Omega has no recurrent output edge. Therefore for the joint recurrent Jacobian $J$ on $(h,s)$,

$$
\rho(J)\le\sigma_{\max}(J)\le\|C\|_2\le\sqrt{\|C\|_1\|C\|_\infty}\le\max(\|C\|_1,\|C\|_\infty).
$$

The implementation bounds each submatrix with $\sqrt{\|W\|_1\|W\|_\infty}$ in float64 and rejects the last maximum above .999999. This sufficient guard is conservative. Its real-arithmetic proof transfers if accumulated absolute upper-bound error is below the margin. This is no interval-arithmetic certificate. A power estimate $\hat\sigma$ alone is generally a lower estimate. To certify use $\hat\sigma+\epsilon\le1$ with a justified error bound. Checking $W_{hh}$ alone misses $B$ and cross terms. For instance $W_{hh}=.2I$ passes the old test while $B=1.2I$ expands near zero. This sidecar starts with $W_{hh}=-.25I,V=.5I$, giving .75. Other matrices, pass embeddings, biases and output start at zero. The initialization leaves slack for learning without changing the pin.


## 8. Soft versus hard

For the same prefix with fixed inputs let $F_i=\sum_{k\le i}p_k$ and $J$ be the hard choice. Subtracting cancels the residual,

$$
\|h_{\rm soft}-h_{\rm hard}\|_2
=\left\|W_o\sum_{k\ne J}p_k(h_k-h_J)\right\|_2
\le\|W_o\|_2\sum_{k\ne J}p_k\|h_k-h_J\|_2 .
$$

With $D_-,D_+$ the largest left and right distances (empty maxima zero), the sum is bounded by $F_{J-1}D_-+(1-F_J)D_+\le\tau D_-+(1-\tau)D_+$. Another bound is $2\sqrt d(1-p_J)$. High $\tau$ limits the right tail alone. At default, .875 of mass lies before the hard choice. For state or Omega use the same proof without $W_o$. This local bound does not control all future prefixes. On identical teacher-forced sequences, let $G=L_{\rm current}-L_{\rm soft}$ and $D=L_{\rm hard}-L_{\rm soft}$. The realized gain is exactly $G-D$. If $D\ge G>0$, the apparent gain is lost. Correct on development data by adding $\gamma\|h_{\rm soft}-h_{\rm hard}\|_2^2$ and hard-path CE with the discrete choice frozen, retaining soft CE for the head. Freeze $\gamma,\tau$ before a new holdout. Never adjust on scored prompts.

## 9. Cache and prefix

The existing 46-layer attention cache remains unchanged. The new block is position-local and has no independent attention projections. Its per-pass key and value are identity aliases of $h_k$, plus $s_k,\Omega_k$. Adding a second causal attention here would alter the requested equation. For token $i$, snapshot $k$ stores pass $\min(k,J_i)$. The active index set is $\{i:J_i\ge k\}$. Gather active inputs, scatter results out of place and leave every other row unchanged. Induction over $k$ proves the snapshot formula. Training computes all passes. Decode releases earlier local snapshots since the next token never reads them.

For equal prefixes the base causal cache gives identical $h_0,s_0$ in exact arithmetic. The same condition, weights, prior and threshold give equal passes by induction. Thus the one subsequent fast-weight update also agrees. Induct on token position. Floating-point differences near a threshold can flip depth, so preflight checks cached versus full logits and fast weights within $10^{-4}$ absolute and relative tolerance. Tie rule is $\ge$. Use immutable conditions and route per request. No padding or cross-session cache reuse.

For $B$ requests, $T$ local token positions and $b$ bytes per scalar, worst-case logical loop cache is $4BTb(2d+r+o)$ with independent keys and values. Aliasing reduces this to $4BTb(d+r+o)$. At float32 that is **9,072** or **4,976** bytes per position. The base KV and Trinity arrays cost $46(2d+r)4=104,144$ bytes per cached token and the fast matrix costs 4,096 bytes per sequence. These are payload sizes excluding masks, temporary tensors, allocator overhead and autograd. A full forward has a 2,048-token limit. A stream of evidence can grow on disk while a single request stays bounded.

## 10. Parameters and compute

The shared projection cost is $A_0=2d^2=131072$ MACs. Cache $Ah_0$ once. Each pass adds $Q=(d+r)^2+o(d+r)+d+r+o+a=96783$ dense MACs including the head. New parameter count is $A_0+Q+4d+d+r+o+1=229191$. New total is 23,865,057 for a model with a resident sidecar. Reuse the same tensors every pass. Here one MAC counts one multiply-accumulate. Nonlinearities, mixing, bias, scalar normalization, guarding, memory traffic and training backward are outside this dense count.

| Route | Added parameters | Incremental dense MACs per input token |
|---|---:|---:|
| Current, bypass | 0 | 0 |
| Ordinary, same tensors once | 229,191 | 227,855 |
| Fixed 2 | 229,191 | 324,638 |
| Fixed 4 | 229,191 | 518,204 |
| Adaptive hard | 229,191 | $131072+96783\,\overline J$ |
| Adaptive full soft forward | 229,191 | 518,204 |
| Hypothetical sampled depth 1.875 | 229,191 | 312,540.125 |

The last row is a proxy only. The single-pass arm matches allocated parameters. It leaves unused embeddings and halting decisions inactive, so it cannot establish equal effective capacity. For a cached token attending $t$ keys the shared dense cost under this convention is

$$
C_0(t)=dr+46(4d^2+2d\cdot414+(2d+r)t)+45(42d+42^2+2\cdot12\cdot42)+4dn+n^2+4096d
=23513924+26036t .
$$

Add $62d=15872$ when projecting a nonempty supplied cond62, including a supplied zero vector, per sequence per forward (amortize across prefill). This counts the fast read and excludes elementwise outer-product writes. Measure wall time and peak memory separately. The four-pass route performs up to four extra block passes, never four full houses.

**Locked compute test.** Use disjoint development and final prompt families. Fit ordinary, fixed 2, fixed 4 and adaptive copies with identical source draws, token budgets, seeds and starting base. Include bypass. Report each training cost. On development only, freeze weights, threshold, decode policy and one fixed comparator minimizing the absolute difference in mean executed MACs, breaking ties toward smaller depth. Also report both fixed arms. To match fractional depth between 2 and 4, assign a precommitted fraction $(\overline J_{\rm dev}-2)/2$ of matched-length sequences to 4 using a fixed random permutation independent of prompts. Below 2 mix one and two similarly. Report actual test compute even when it drifts.

Let $L_a$ be total held-out answer negative log probability divided by the **same** number of supervised tokens for every arm. Let $C_a$ be total executed MACs including all input tokens per supervised token. Use $L_a+\mu C_a$ with fixed $\mu\ge0$ in nats per MAC and report $(L_0-L_a)/(C_a-C_0)$ for positive increments. Never divide raw loss by depth, which rewards wasted work. The primary resource comparison is lower hard $L$ at no higher compute than the locked control and improvement over current within the allocated budget. If compute exceeds budget the equal-cost claim is unproved. Bootstrap paired prompt families for uncertainty. The supplied depth probe replays **one** trained sidecar at different depths. It measures mismatch, not the winner of this separately fitted experiment.

## 11. Condition and causal intervention

For a fixed $h_0,s_0$ the recurrence has no direct $c$ input outside the head. Thus

$$
\nabla_c\lambda_k=\lambda_k(1-\lambda_k)M w_c,\qquad
\nabla_c E=-M w_c\sum_{m<K}D_m\lambda_m(1-\lambda_m).
$$

For finite logits and $K>1$ the scalar sum is positive. The direct soft depth is locally sensitive iff $Mw_c\ne0$ on freely variable coordinates. On constrained data test the projection onto available contrasts. Hard depth is piecewise constant. A hard difference requires crossing a threshold. With $h_0,s_0$ fixed, alternate correct, cyclically permuted **rows** with identical masks, and zeros only at the head. Reject a constant shuffle. An executed-depth change under the paired intervention proves operational control on that sample. A useful signal further requires better hard held-out performance than both negative controls at matched cost. Identical $w_c^\top Mc$ over the support proves direct decoration there. A constant predicted depth or a null finite trial alone cannot prove global irrelevance. Holding the base input fixed is essential because the base also uses cond62.

| Slots | New route contract |
|---|---|
| 0 to 11 | DERIVED numerical senses from the Onyxx record |
| 12 to 17 | DERIVED, exactly float32 HER54 output_condition54[12:18] |
| 18 to 29 | Rigetti SIMULATED |
| 30 to 41 | Rigetti derivative SIMULATED |
| 42 to 53 | IBM respark RECORDED-derived, traceable to RECORDED input |
| 54 to 61 | Step, DERIVED except runner slots 56 to 58 RECORDED-derived |

The route uses **zeref-loop46-her54/v1** in addition to the existing cond62 builder. Training and owner use the same pinned Onyxx record, clock, six coordinates and mask. An absent record produces zero with mask false. A present zero stays present. Legacy simulated bands in slots 12 to 17 are never relabeled. The new route accepts no direct MEASURED input. That label requires fresh real device input and opt-in. The guest boundary refuses owner records. This adapter does not migrate the browser or rewrite historical training rows. With zero recorded cond62 training rows in the supplied baseline and all masks off in this trial there is no evidence of learned condition control. No live quantum link, entanglement or speedup is inferred.

## 12. Hebbian dose

The existing module computes $q,k,v$ by tanh projections of the normalized selected token. The read precedes the update. For $n=32$,

$$
y_t=x_t+\sigma(g)W_{\rm read}F_{t-1}q_t,\quad
D_t=.9F_{t-1}+.1v_tk_t^\top,\quad F_t=D_t/\max(1,\|D_t\|_F).
$$

Intended delta $D_t-F_{t-1}$, applied delta $F_t-F_{t-1}$, and cap correction $(1/\max(1,\|D_t\|_F)-1)D_t$ are separately auditable. The radial projection gives $\|F_t\|_F\le1$ and $\|\Delta_{\rm applied}\|_F\le2$. Each native call performs $BT$ updates for $BT$ unpadded input tokens, with one fast matrix per sequence. This count includes prefill. The final generated token is not counted until consumed. The sidecar never calls memory. For repeated identical input without a cap, $J$ writes would give $.9^JF+.1(1-.9^J)/.1\,vk^\top$ in place of $.9F+.1vk^\top$. Even a bypassed hidden update would then change memory. Under clipping, intermediate projections change it further. This fast matrix resets on every test. The training-time tick synapse is a separate mechanism.

## 13. HER54 identity and rollback

The returned Trinity mixture or selected $s_J$ and Omega exist only on the local tape. Neither is passed to the oscillator, copied into the base cache, nor stored as owner identity. The frozen upstream HER54 state enters as a read-only numerical summary. The native callback returns only the chosen token tensor and telemetry. Thus the external identity transition for a fixed external input is identical by construction. This is a non-write guarantee, not equality of the inner and outer states.

Every request owns its route and cache. The native CLI binds the pin, parent, tokenizer, release dimensions, sidecar digest, provenance and condition hash. Require trusted independent expected hashes. Recomputing an expected digest from untrusted bytes would provide no provenance. Preflight compares bypass, shadow and zero-output live, then checks the actual candidate prefix. Roll back by starting an off request with the original engine and fresh cache. Never reuse a previous live request's fast matrix. A failed technical check raises before a reply is released. Behavioral results are for corrective education and do not disable growth. The single-writer evidence journal fsyncs every event and requires the independently retained head when reopened. It detects edits and missing rows against that anchor. A hash chain alone does not authenticate a malicious replacement of both data and anchor.


## 14. The decision experiment

The [trial](../scripts/zeref_recall46.py) tests retention of arbitrary bindings after interference. This operationalizes independent recollection narrowly. It cannot establish consciousness, a wall-clock crossing date, general competence or the ability to learn from ordinary chat without optimizer updates.

1. Bind the full base hash and freeze all base parameters. Before scoring, commit the plan locally to the first chain row, with seed 20261227, script hash, 64 pairs of new Kivu identifiers, 128 unique four-digit dock codes and one randomly assigned taught item per pair. Use separate deterministic streams for sampling, assignment and training order. The seed and cutoffs are design choices. This was a local lock without external preregistration.
2. Pretest every item using two prompt forms. The first asks for its dock. The second asks for the destination on a parcel label. A pre-hit invalidates the trial. No rerolling. The original lesson prompt differs from both test forms. These are two applications of one association, not independent samples.
3. Give only the taught member five answer-supervised updates in five shuffled epochs. SGD learning rate .002 and gradient norm clip 1. This totals 320 updates to the shared sidecar alone. Save, verify and reload it. Evaluate every item in greedy hard mode. Then perform 640 unrelated single-digit addition updates without the identifiers or codes. Save, verify, reload and repeat. The delay is an optimizer dose, not two public cycles or a claim of overnight retention.
4. Every evaluation starts with a fresh cache and zero masks. No teacher, oracle, system message, retrieval, sensors, feedback, history or fast-weight carryover. The scorer stores the verbatim decoded reply. Only leading and trailing whitespace are stripped for the exact four-digit comparison. Zero partial credit. Keep every failure. The application prompt is a context change, not a multistep reasoning test.
5. A member passes only if **both** prompts are exact **both** immediately and after interference. Let $T,C$ count passing members per arm, $W$ taught-only wins, $L$ control-only wins, $d=W+L$. Under the sharp assignment-invariant null, independently randomizing the treated member of each pair makes the directions of discordant pairs fair signs conditional on their identities. Thus

$$
p_{\rm one} = 2^{-d}\sum_{k=W}^{d}{d\choose k}.
$$

For zero discordances $p=1$. Count pairs, never prompts as independent samples. Shared-weight spillover limits interpretation to this assignment experiment. The rule fixed in the script requires $T\ge52$, $C\le6$, $T-C\ge32$, $p_{\rm one}\le.01$ and a complete technical audit. The margin condition is redundant given the first two but explicit. This is a stringent observed-rate decision, not a confidence bound on future tasks. A failure triggers corrective education only. An invalid, incomplete or contaminated trial gives no decision. Retire all published pairs from future confirmatory trials.

## Reproduction

Use a checkout of this branch, Python 3.12, CPU torch 2.8.0, tokenizers 0.21.4, safetensors and pytest. Set CK to the extracted verified candidate-0-000320 directory from the round above. Use a new output path. This experiment is local and consumes no live device input. The paths below are relative to the checkout. The delayed sidecar in this command is for isolated replay only.

```bash
python -m pytest -q tests/test_zeref_loop46.py tests/test_dynamic_loop_shadow.py tests/test_cond62.py models/rawrphos/tests/test_hebbian.py
python -m scripts.zeref_recall46 "$CK" trial125 --seed 20261227
python -m scripts.zeref_recall46_audit trial125/events.jsonl "$FINAL_HEAD"
python -m scripts.zeref_depth46 "$CK" trial125/delayed.pt "$DELAYED_SHA"
python -m scripts.zeref_loop46 --checkpoint "$CK" --ledger shadow.jsonl --prompt "Hello Zeref"
python -m scripts.zeref_loop46 --checkpoint "$CK" --mode live --weights trial125/delayed.pt --sha "$DELAYED_SHA" --ledger native.jsonl --prompt "Hello Zeref"
python -m scripts.zeref_loop46 --checkpoint "$CK" --mode off --ledger rollback.jsonl --prompt "Hello Zeref"
```

Use the independently retained final head and the sidecar SHA printed by the corresponding run. Serialized archive bytes and thus the chain head may differ between environments. For subsequent requests against the same ledger, pass the prior head with **--head**. For local owner input only, **--onyxx** takes the approved cycle record and **--source** takes its previously trusted SHA-256. Empty input is the explicit neutral route. Keep evidence and test responses outside training. No serving endpoint, merge, dispatch or browser rollout is part of these commands.

