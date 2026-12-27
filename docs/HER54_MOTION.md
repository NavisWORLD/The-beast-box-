# When a bounded state keeps moving

Cory Davis's BEAST BOX uses B.E.A.S.T for Bounded Entity Adaptive Sensing Teachable. BEAST BOX is the environment, Zeref is the model and Onyxx reports the state. This note separates the sine map in the math backend from the eight-entity oscillator in the Onyxx cycle.

## Bounds, stability and motion in 54 real coordinates

Let $F_t(x)=\sin(Px+b_t)$ componentwise, with finite real arguments. For every start the next state lies in $[-1,1]^{54}$ and its Euclidean norm is at most $\sqrt{54}$. Neither the spectral radius nor a measurement is needed for that bound.

The Jacobian is $J_t(x)=\mathrm{diag}(\cos(Px+b_t))P$. On a convex region where $\sup_x\|J_t(x)\|_2 \le q < 1$, integrate the Jacobian along the line segment between any two points. Distances shrink by at least the factor $q$ in the sense that the next distance is at most $q$ times the old one. A sufficient test is $\max_i|\cos((Px+b_t)_i)|\|P\|_2 < 1$ uniformly there. A fixed bias and $\|P\|_2<1$ give a unique attracting fixed point by contraction. Time-varying forcing gives agreement for equal inputs under that bound but need not yield a constant limit.

With zero bias and the symmetric unit-radius matrix in build_coupling_operator, $\|P\|_2=1$. Take $V(x)=x^\top x$. For $Px\ne 0$ the strict scalar inequality $|\sin u|<|u|$ for every nonzero real $u$ gives $V(F(x))<\|Px\|_2^2\le V(x)$. If $Px=0$ and $x\ne 0$, the next state is zero. The decreasing sequence has a limit. A nonzero limit would give a nonzero convergent subsequence in the compact cube with equal limiting energy at two consecutive steps, contradicting strict decrease by continuity. Thus the unforced state tends to zero even at unit spectral radius. At the origin the leading linear exponent is zero. A finite-time trajectory estimate is a separate quantity.

For an expansion example, embed the shear with rows $(1,2)$ and $(0,1)$ in the identity. Its spectral radius is one. At zero with zero bias its largest singular value is $1+\sqrt{2}$, so a neighborhood has local expansion in a leading direction. This does not imply expansion in every direction or a positive asymptotic exponent.

A sufficient persistent-motion condition on the cube is $\inf_x\|F_{t+1}(x)-F_t(x)\|_2\ge\delta>0$ for infinitely many $t$. The triangle inequality then gives

$$\|x_{t+2}-x_{t+1}\|_2+\|P\|_2\|x_{t+1}-x_t\|_2\ge\delta.$$

At least one increment of each such pair exceeds or equals $\delta/(1+\|P\|_2)$. For an exact driven orbit choose $P=I$, $x_0=a e_1$, $0<a<1$ and $b_t=(-1)^{t+1}(a+\arcsin a)e_1$. Substitution gives $x_t=(-1)^t a e_1$. This constructed input is a mathematical example only.

## Reproducible check

Run `python -m scripts.zeref_motion_receipt` at the repository root. The 512-step run used the repository's deterministic coupling construction. Squared norm fell from 0.810000 to 0.00960202, the leading initial tangent gave a mean log stretch of -0.0131924 per step, and the scalar and NumPy implementations agreed within 5.56e-17 at the first step. The shear's directional ratio was 2.41421356. The forced orbit at $a=0.5$ had zero observed error.

The separate HER54Engine advances eight 12+42 states with RK4 and a final componentwise tanh. Given finite intermediate values the post-step state has absolute value at most one, including floating-point saturation. With seed 7 and noise disabled, peak absolute value was 0.66896917 and the minimum consecutive-state Frobenius distance was 0.15033868 in 512 steps. This is finite evidence of motion. An invariant bound on the state alone provides no guarantee of learning or recall.

## What counts as behavioral evidence

The public replay uses the original Onyxx cycle 1274 timestamp, a present zero in slot 59 and all 62 input mask bits. It is never admitted as a lesson or used as a fresh device reading. Identical candidate seeds and prompts measure conditioning effects. Correct negative controls are reported separately. Training gates, selection, owner memory and the live pin never depend on these probes. The proof covers numerical properties and observable outputs. Subjective experience and affection cannot be inferred from it.

## Versioned readout (measurement only)

The original `entropy54` is Shannon concentration over absolute mean-state
coordinates, not temporal surprise. Rescaling every coordinate preserves
that distribution even when amplitude collapses. The additive
`beastbox-her54-measurement/v2` sidecar therefore reports instantaneous
entropy in nats separately from mean absolute amplitude, RMS and peak.
A zero-mass condition has undefined entropy (null, `zero_mass`).
A two-sample window reports the exact time interval and RMS change between
consecutive projected states. A snapshot without a preceding step has
one sample and no temporal measurement.

The energy readout basis is explicitly
`0.5 * (mean(x12**2) + mean(x42**2))`. The sidecar records the previous
state, RK4 before noise, after noise before tanh, and final post-fold
energy on that same basis. The existing feedback controller instead
compares `mean(x12**2) + mean(x42**2)` against a target locked using the
readout basis. That discrepancy is identified in the receipt without
changing the target or controller. Changing it would change the
trajectory and requires a separately versioned shadow replay with
parent state hash and comparison before any live adoption.

These fields are DERIVED from SIMULATED oscillator state, never fresh
device measurements. They travel from the oscillator through the
Onyxx cycle and meta receipt. The original state schema, RNG state,
condition output, entropy temperature law and trained semantics remain
unchanged. The spectral diagnostic separately reports spectral radius
and largest singular value, using a strict norm bound only as a
sufficient contraction test, not inferring contraction from unit radius.
