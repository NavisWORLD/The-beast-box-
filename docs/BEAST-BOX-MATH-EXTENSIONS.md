# BEAST BOX mathematical extensions and verification contract

Status: proposed reference definitions. These functions are not production-integrated merely because this specification exists. Promotion into HER54, CNS, or RAWRPHOS requires independent tests and an explicit integration change.

## 1. Spark recurrence and local stability

\[
N_{t+1}=\sin(pN_t+b_t),\qquad
\frac{\partial N_{t+1}}{\partial N_t}=p\cos(pN_t+b_t).
\]

For fixed input bias \(b_t=0\), the zero state is a fixed point. Its derivative is \(p\). Thus it is locally contractive for \(|p|<1\), neutral at \(|p|=1\), and locally expanding for \(|p|>1\). For all states and biases, the global Lipschitz bound is \(|p|\).

## 2. Therium bounded coupling

For \(X_i,P_t\in\mathbb R^{54}\), \(N_t\in[-1,1]\), finite \(W_T\in\mathbb R^{54\times54}\), and \(\beta\ge0\):
\[
\mathcal T(X_i,P_t,N_t)=\beta N_t\tanh(W_T(P_t-X_i)).
\]
The tanh is elementwise. Therefore \(\|\mathcal T\|_\infty\le\beta\), and \(\mathcal T(X_i,P_t,0)=0\). This bound is conditional on the stated input and parameter constraints.

## 3. HER54 Gaussian kernels

The existing kernel remains:
\[
K_{ij}=\exp\left(-\frac{\|X_i-X_j\|_2^2}{2\sigma^2}\right).
\]
A separately named dimension-normalized comparison is:
\[
K^{(d)}_{ij}=\exp\left(-\frac{\|X_i-X_j\|_2^2}{2d\sigma^2}\right).
\]
The second kernel changes the effective length scale by \(\sqrt d\). It must not silently replace the existing \(\sigma=0.5\) kernel. Tests must identify which kernel generated each result.

## 4. Prime-Spectral bridge and scale control

The raw arithmetic features remain available as six value/derivative pairs:
\[
a_k=(p_k^{m_k},m_kp_k^{m_k-1}),\quad
p_k\in\{2,3,5,7,11,13\}.
\]
For a scale-controlled experimental bridge, transform each raw coordinate with the monotone signed compression \(g(x)=\operatorname{sgn}(x)\log(1+|x|)\), then normalize the arithmetic 12-vector and harmonic 42-vector independently by RMS with a documented epsilon. Concatenate the two normalized blocks. Preserve the raw vector and transformation metadata in receipts. This is a proposed fusion policy, not a claim that the original raw arithmetic representation was normalized.

## 5. CNS coordination contract

Let \(H\in\mathbb R^{8\times54}\), \(\bar H=\frac18\sum_iH_i\), \(X=[X_{12}\parallel X_{42}]\in\mathbb R^{54}\), and define matrices so each projected term has the same output width \(q\):
\[
C=\operatorname{LayerNorm}(W_SS+W_H\bar H+W_PP+
\operatorname{sigmoid}(w_gN+b_g)\odot W_XX).
\]
The concrete input widths, output width, parameter shapes, and LayerNorm axes must be fixed by the implementation and covered by shape tests. This formula alone does not prove the current CNS code uses this controller.

## 6. StateAttention bias

\[
B_{state}=\alpha\tanh\left(\frac{(X_{12}W_q)(X_{12}W_k)^T}{\sqrt{d_s}}\right),\quad \alpha\ge0.
\]
This guarantees each bias element lies in \([-\alpha,\alpha]\). It does not by itself prevent the complete attention softmax from becoming sharply concentrated because the query-key logits may still be large.

## 7. CHSH reference value

The local-hidden-variable bound is \(|S|\le2\); the quantum Tsirelson bound is \(2\sqrt2\). The quantum bound is 41.421% above 2. These are theoretical reference bounds. A classical BEAST/Python calculation of these constants is not a Bell experiment and is not evidence of a physical Bell violation.

## 8. Evidence requirements

A study cycle is learning-eligible only when a validated, non-duplicate study event is consumed by the Appetite loop. A learning receipt must record the event identifier, mode, rule, pre-update weight norm, post-update weight norm, Frobenius delta, and source chain head. Heartbeat cycles must never be labeled learning.

A checkpoint promotion requires the same frozen held-out prompts and rubric before and after, a non-overlapping training/held-out split, chained evaluation hashes, positive score improvement or negative loss delta, and zero regressions on safety and interface contracts. No checkpoint is promoted by this specification alone.
