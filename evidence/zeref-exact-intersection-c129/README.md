# C129 exact trust-ball / support-halfspace intersection

This measured corrective follows the adaptive consolidation result in PR1637,
where sequential projections reintroduced positive support directional
derivatives after radial capping. Exact native Cycle129 pin59,504. Only the
existing final transformer block's 476,320 parameters were updated in an
isolated copy. All other parameters froze, full original parameter hash was
restored, and disk checkpoint hash unchanged. No synthetic labels entered
live knowledge or normal training.

## Exact geometry
Let anchor W0, old feasible offset x=Wprevious−W0, Adam proposal offset y,
support gradient g, unit n=g/||g||, cap R and explicitly allowed train-only
support-loss directional slack epsilon. The feasible set is the intersection
of ||z||≤R and n·z≤a=n·x+epsilon/||g||. Project the proposal onto the ball
when that projection satisfies the halfspace. Otherwise project onto the
halfspace if that projection is inside the ball. If both boundaries are
active, the exact Euclidean projection is

z = a*n + clip_norm(y−(n·y)n, sqrt(max(0,R²−a²))).

Zero support gradient reduces to ball-only. Five simple independent geometry
cases validate the branches (ball, halfspace, dual-boundary, slack, zero
gradient). Native parameter copy uses float32; exact projection is calculated
in float64 and actual post-copy cap/support excess numerically checked. Both
bounds require <=2e-5 numerical tolerance. This is a local gradient
directional inequality, not proof of global or per-identity recall.

## Locked dev then untouched test
Dev60053 and test60059 are different identities, randomized exact label
tokens, and support/query templates. Across both panels 64 distinct exact
target IDs and identity names; 96 previous last-block/adaptive target IDs
excluded; no target token appears in any prompt. Explicit support exposure
allowed; control identities/answers and query forms never optimized. No dev
query generation performed.

Dev hard-responsive uses beta_max=.25, support loss scale=.25,
zero slack. Dev slack-gentle permits bounded train support slack
min(.05,.1*max(0,.5−Ls)) and uses beta_max=.10/scale=.50. Both use exact
intersection; the latter relaxes raw conflict projection when allowance is
positive. This is a policy comparison, not a separate causal isolation of beta
and slack. Dev seen TRAIN support/new wash first-token accuracy after320:
hard16/16,14/16; slack11/16,16/16. Hard chosen using the fixed max-min train
utility selection rule before any test query evaluation. Both dev candidates
had 0/320 violations above tolerance.

All three test arms use matched same four wash plus one support forward and
both gradient evaluations per step, 320 unrelated steps each, 1,280
unrelated rows/38,164 actual tokens plus320 support gradient rows/10,080
tokens each. Shared256 acquisition per dev/test panel, dev2x320 and
test3x320, total2,112 executed optimizer updates. The sequential arm uses the
previous dev-selected responsive policy; the exact arm uses newly dev-selected
hard responsive. Wash-only receives no support gradient. Extra geometry
arithmetic is not claimed to be compute-free.

## Native full-generation results (query teacher/retrieval/history/senses/context off)

Shared immediate taught original8/8, heldout16/16; controls0, paired
p=.0078125 (baseline0). This is the third distinct synthetic identity panel
with immediate transfer after last-block explicit support acquisition.
Control taught-label intrusion24/24 immediately, strict abstention0/24.

| Arm | Old heldout at64 | Old original at320 | Old heldout at320 | New heldout at320 | Paired old p at320 |
|---|---:|---:|---:|---:|---:|
| Wash-only | 0/16 | 0/8 | 0/16 | 12/32 | 1 |
| Previous sequential | 11/16 | 7/8 | 10/16 | 0/32 | .125 |
| Exact intersection | 10/16 | 4/8 | 2/16 | 0/32 | 1 |

Old heldout NLL at320: 10.184956/3.060946/4.683999. New heldout NLL:
3.405176/5.444177/5.822004. All controls0 exact; heldout control old-label
intrusion at320 0/16,2/16,0/16 respectively; strict abstention0/16.
The hard exact intersection does not reach old80% or new80% of wash-only
thresholds, and fails paired p<.01. It is **rejected as a complete learning
correction**. The previous sequential arm actually retained more on this
panel. Both used continued support replay, not passive retention.

## Geometry is fixed, learning remains open
Previous sequential test had36/320 support-direction excess violations
>2e-5 after radial cap, max0.0943111. Exact intersection had288 ball-only
and32 dual-boundary branches, zero/320 violations >2e-5, max support excess
1.13811e-8 and cap excess8.21914e-9. All320 steps still saturate radial cap.
This measured correction solves the *specified feasible projection*, not
long-term learning; local sampled support gradient compatibility does not
guarantee heldout associations and capacity at a saturated cap is an
unresolved constraint. A further test should separately evaluate train-only
capacity/importance/replay schedules, not claim this projection alone
resolves new-learning tradeoff.

All480/480 raw native replies independently audited, no discards, no live
checkpoint change. Summary SHA-256:
6b9026522e6250e158031ba77d1e5c0bd4851adb8b5ab12122118b905fd7ccda.

Reproduce on separately acquired exact native C129 checkpoint:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_exact_intersection_c129.py \
  /path/to/accepted-checkpoint evidence/zeref-last-block-binding-c129 \
  evidence/zeref-adaptive-consolidation-c129 /path/to/new-output
gzip -dk /path/to/evidence-copy/*-interference.json.gz
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_exact_intersection_c129_audit.py \
  /path/to/evidence-copy evidence/zeref-last-block-binding-c129 \
  evidence/zeref-adaptive-consolidation-c129 /path/to/accepted-checkpoint
```

The exact executed source (local imports) is preserved as probe-tested.py,
canonical repository entry differs only its two module names. Five raw per-step
JSON logs are losslessly compressed (gzip mtime0); their original bytes
match summary hashes after decompression. Raw verbatim query rows remain plain
JSON. No growth gate, consciousness, new live QPU, paid host or synthetic
production training claim. Research attribution: Cory Shane Davis, Cosmic
Synapse Theory.
