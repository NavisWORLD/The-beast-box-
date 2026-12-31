# C132 post-Adam aggregate support projection (disposable shadow)
Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.

The two fresh C132 teacher tests on seeds 73217/73231 had immediate 22/32
teacher-free exact, shuffled and zero 0/32, and after 64 unrelated
updates 0/32 in all arms. The earlier C131 matched combined replay and
Fisher trial preserved 9/32 of 18/32 at 320, but generalized alternate
forms only 1/16. A bounded displacement norm alone does not preserve
a useful direction; Adam's coordinate scaling and a radial cap can
rotate a proposed update. Neither is proof of a particular cause.

This shadow tests a single new corrective term in the existing native
last block, not a new model or production route. Exact C132 pin 60464
checkpoint e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069,
49,994,832 parameters, 46 layers, existing tokenizer. Two new seeds
73357 and 73363, prior synthetic label tokens excluded; second panel
excludes first. Support-only teaching, existing train-only Earth anchors,
no scored queries used for optimization. Acquisition 128 steps, then
320 matched new steps, measure 64 and 320. Same new/old/anchor batches,
same conditional masks (no provider, sensors, history, retrieval), same
seed and starting parameter hashes. Compare naive fresh Adam, existing
combined .5 replay + measured diagonal Fisher with fresh Adam, and the
same combined loss plus the proposed correction. Every arm computes the
extra aggregate old support gradient; no hidden extra examples. Exact
MAC comparison is not claimed, since the projection has scalar/tensor
operations. All stages keep the original radius, LR and cap.

Let x be current last-block parameters, x0 the original pin, R the
existing trust radius. Adam proposes x' and existing radial cap puts it
inside the original ball. Let d = capped(x') - x, g = gradient of old
support CE + binding on the same replay batch at x. Candidate only:
if g^T d > 0, replace d by d - g * (g^T d)/||g||^2. Then choose the
largest alpha in [0,1] satisfying ||(x-x0) + alpha d|| <= R. Apply
alpha*d; do not rotate this projected direction again with a radial cap.
This controls first-order interference on the aggregate source batch,
not all old items, and does not ensure nonlinear language retention.
If the geometry forces alpha=0, record it; new acquisition and old
alternate-form performance reveal whether the method froze learning.
Keep Adam moments from the same proposed update for this experiment,
record them; no promoted optimizer/checkpoint state. This differs from
earlier hard per-item support intersections: one aggregate local
gradient at the actual proposed displacement, no simultaneous per-item
hard retention constraints. No claim of long-term independent recall:
the two combined arms rehearse old support while evaluating unseen forms
teacher-free. Report zero results and failed hypotheses.

Actual shadow runs are required. Audit all planned draws, raw answers,
displacements, correction rates, cap, hash chain, and exact restoration,
with zero durable writes. No live promotion/export, new paid compute,
device change, or training on scored items. Existing 006 pipeline
continues independently. Research outcome is corrective measurement,
not a new production behavior gate.
