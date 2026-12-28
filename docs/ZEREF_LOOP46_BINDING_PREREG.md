# Loop46 selective binding and adaptive inference preregistration

Cycle 125 follow-up to PR 1566. The native loop46 boundary stays opt-in.
Production pin 58,224 is unchanged, live routing default is unchanged, and
no architecture is replaced. This document freezes the objective, the
targets and the audit rules before any scored run. Targets are measurements
that trigger corrective education on a miss. They never block growth,
promotion, live Hebbian weights or wake authorization.

## Objective

For one training association with own answer a and swapped answer a-prime
from its paired control member, define summed answer NLL under the soft
branch and the swap margin

    M = NLL(a-prime) - NLL(a)

M = ln 9 means the own answer is 9 times as probable as the swapped one.
The binding term is

    L_bind = alpha * T * softplus((ln 9 - M) / T)

with T = 0.5 frozen. Its gradient in M is -alpha * sigmoid((ln 9 - M) / T),
so pressure is strongest below target and fades above it. Alpha ramps from
0 to alpha_max = 0.1 over 100 steps, starting only after opening: the first
pre-update step with ||W_o||_F > 1e-8 and core gradient norm > 1e-10 on
soft CE, halt head and W_o excluded. Before opening alpha is exactly 0,
because W_o = 0 blocks every other new-parameter gradient and a margin term
then would only push on a closed path.

The full step objective is

    L = CE_soft + gamma * CE_hard + L_bind + beta * E[depth]

with gamma = 1.0 frozen. CE_hard runs the hard branch with soft=False.
Stopping depth J is a detached Boolean decision per token, so CE_hard
trains the executed passes and W_o but gives the halt head no gradient.
CE_soft retains the halt gradient through the mixture masses. Ponder beta
ramps from 0 to 0.001 over 100 steps only after acquisition is measurable:
development margins with 95 percent CI lower bound above 0. Beta is never
charged before opening or before measurable acquisition, which removes the
early collapse pressure named in the loop46 proof.

Binding training uses training associations only. Scored prompts, paraphrase
prompts and scored association ids are refused by guard in the training
step. The swapped answer is the paired control code, never a scored answer
to a scored prompt.

## Execution controller

Hard inference gathers only active token rows each pass. A token whose
cumulative stopping mass reaches tau = 0.99 leaves the active set and is
not computed in later passes. The tape records active_counts per pass and
executed, and hard executed must equal the sum of depths. Soft training
executes all four passes for every token and is billed as such. Compute is
never reported as expected depth when executed count is available.

## Hebbian writes

A cached live forward commits exactly one Hebbian fast-weight write per
token, returned in the cache for the caller to persist. Training, swap and
hard counterfactual branches run without cache, commit zero writes, and
their fast weights die with the forward. Route accounting exposes
committed_writes and counterfactual_forwards separately. Any receipt with
a counterfactual committed write fails audit.

## Splits and prompts

Pairs split disjointly by association into train, dev and test, half,
quarter, quarter. The taught member of every split is trained with the
training prompt form only. Dev margins gate acquisition and nothing else.
Test associations are scored for targets and never used for coefficient
choices. Paraphrase prompts are scored prompts: never trained, in any
split. Control members are never trained. Copy audit must show no answer
verbatim in any training prompt or context. Full trial size is 160 pairs
giving 40 test pairs minimum for the paired test; the pilot dispatch uses
64 pairs and is labelled pilot, so its target verdict is a measurement of
the pilot, not the preregistered trial.

## Targets, as measurements

- Mean test margin at least ln 9, with 95 percent CI lower bound above 0.
- Immediate exact at least 80 percent on taught test associations.
- Taught versus control paired one-sided sign test p below 0.01.
- Paraphrase exact at least 70 percent.
- Delayed exact after wash at least 80 percent of immediate exact.

A miss on any target sets corrective_education true and growth_blocker
false. Verbatim prompts, argmax tokens, answer tokens, depths and active
counts are recorded per scored row. Teacher-forced argmax exact is labelled
as such and is never reported as free generation.

## Arms and ablations

Compute-matched arms: bypass (off, zero extra MACs, disclosed unmatched),
ordinary fixed1, fixed2, fixed4 and adaptive hard. Adaptive is matched
after the run to the fixed arm nearest its measured executed MACs per
token, with both neighbours reported. Cond62 arms: correct, shuffled
(batched rows only, matched masks, nonconstant rows required) and zero.
One-factor ablations: alpha_max = 0, gamma = 0, beta_max = 0, halt head
frozen, and bottleneck arms zeroing the Omega readout, the Trinity state
at the boundary, or the cond62 slice of the halt head, one at a time.

## Evidence audit

A run receipt must name the pin hash, seed, split sizes, opening step,
acquisition step, per-step alpha, beta, gamma, margin, executed counts and
committed writes, plus verbatim scored rows. No receipt, no claim. A pilot
receipt on the pinned checkpoint is sidecar training only: it changes no
pin, no export and no live default.

## Dispatch

Workflow zeref-loop46-binding-objective.yml is manual dispatch only. It
downloads the pinned checkpoint release, verifies its SHA, runs
scripts/zeref_objective46.py on the runner and uploads the receipt as an
artifact. That is the exact training step for the pilot. The full
160-pair trial is the same dispatch with pairs and doses raised, run only
after the pilot receipt is read.
