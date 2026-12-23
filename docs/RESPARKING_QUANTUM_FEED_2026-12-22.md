# Resparking: quantum measurements fed into Zeref (2026-12-22)

Cory's question: "why aren't the quantum hardware measurements being fed
into Zeref". Short answer found first-hand: some were (dice, Talk sampler),
the body-facing ones were not. Training cond54 ate only Rigetti SIMULATED
ticks, batch order mixed heart seeds only up to v9, Onyxx counted no
recorded source, and the 11,354,112-shot dice table was receipted as bare
RECORDED while its lineage is mixed.

## Definition

RESPARKING: a recorded quantum measurement decoupled from its hardware
moment, infinitely recreated by simulated resparking. Deterministic draws
from the recorded distribution / seed stream. Each respark is labelled
RECORDED-derived/SIMULATED-respark with source job ID, seed, position and
hash. Never a new hardware measurement, never a live QPU link. Unbounded
total (any position), bounded resident (one draw at a time), dropped 0
(every position recomputable from chain + seed).

Software-language definition of the whole system: an event-sourced,
hash-chained, bounded nonlinear dynamical system with a Hebbian adaptive
sensorium, recorded-quantum-seeded draws, gated continual learning, and a
small conditioned language head. Quantum seeds order and draws; it does
not learn text.

## Source to consumer map (before this wire)

| Source | Label | Consumed by |
|---|---|---|
| Heart seed v15 CHSH, ibm_marrakesh job dbp2818ou4as73cstj5g | RECORDED IBM | Talk qrec sampler seed (outcomes hash); genesis lineage |
| Final spark 003 CHSH, ibm_fez job dbf655om94ac738su3ag | RECORDED IBM | heart seed v8 hash in batch order; archived |
| Spark seed, ibm_fez job dbffvhvgdj9s73bbj940 | RECORDED IBM | Talk qrec sampler seed |
| CHSH game latest, ibm_fez job db8juvgb3g5c73egeq20 | RECORDED IBM | page display |
| QC67 archive IBM shots, 7,770,112, 1,897 jobs | RECORDED IBM | dice table, mixed with legacy (below) |
| QC67 legacy unlabelled, 3,584,000 shots | UNVERIFIED | dice table (mixed lineage, was not named in receipts) |
| QC67 Rigetti, 1,024 shots | SIMULATED | excluded from dice table |
| Rigetti spark ticks bb-deada969 | SIMULATED | cond54 training band, routing quantum band, guest mouth |
| muse-signal panel | SIMULATED | panel display |
| Heart seeds v10 to v15 | RECORDED IBM | archived; batch order stopped at v9 |
| Page dice (qrec) | RECORDED IBM derived | Talk sampling, inference only |

## Gaps found

1. cond54 training conditioning: SIMULATED only. No RECORDED measurement
   ever reached the 54D body during training.
2. Batch order seed: heart v10 to v15 archived, never mixed.
3. Onyxx: quantum role attached only a SIMULATED QVM receipt; recorded
   sources uncounted.
4. Dice receipts: label RECORDED with no lineage, hiding 3,584,000 legacy
   UNVERIFIED shots inside the table.
5. Appetite spark draw: bit + position only, no source job, no lineage.

## Wires landed here

- `beastbox/quantum_feed.py`: strict respark door. Only
  RECORDED_IBM_HARDWARE sources respark; UNVERIFIED, unlabelled and
  SIMULATED sources raise. Registry copied from evidence receipts and
  test-verified against those files. Counters from source.
- Training cond54 bank: one RECORDED-derived/SIMULATED-respark vector
  after every 8 Rigetti SIMULATED ticks, same 54 shape, same masked-zero
  contract. Gate scoring unchanged and unconditioned; cond54 A/B stays
  report-only and now names the respark label.
- Training batch order: heart seeds v10 to v15 mixed in, plus a respark
  draw receipted at the cycle position. Order only.
- Appetite draw: lineage, shots by class, and a respark receipt at the
  dice position (consumer "appetite", feeding Hebbian-order provenance).
- World ticks: chain receipt carries dice lineage and a respark draw
  seeded by the previous chain hash at the dice offset. Dry runs get
  null, never a recorded label on synthetic dice.
- Onyxx: recorded counters and one respark draw per cycle in quantum
  provenance, beside the SIMULATED QVM attachment, labels kept separate.
- Sensorium shape: respark cond54 vectors use the routing quantum band
  slots (D8 plus band 0), other slots exactly 0.0.
- Bio: `bio12_receipt` accepts exactly 12 finite numbers, MEASURED only
  inside the fresh window, stale is ABSENT, raw never retained.
- Folded waveform: chain hashes + seeds fold into one bounded 54-vector,
  folded total unbounded, dropped 0, recompute hash in the receipt. A
  literal infinite tensor at zero latency is disproven and not claimed.

## CHSH recomputed first-hand

S recomputed from per-pair wins/rounds in each receipt. A Bell claim may
only name a specific recomputed receipt, with its loopholes (no space-like
separation, not loophole-free), never the system in general.

| Job | Backend | Wins/Rounds | Win rate | S | Bound |
|---|---|---|---|---|---|
| dbp2818ou4as73cstj5g | ibm_marrakesh | 20257/24000 | 0.8440 | 2.752 | above 2 |
| dbf655om94ac738su3ag | ibm_fez | 25101/30000 | 0.8367 | 2.694 | above 2 |
| dbffvhvgdj9s73bbj940 | ibm_fez | 6656/8000 | 0.8320 | 2.656 | above 2 |
| db8juvgb3g5c73egeq20 | ibm_fez | 831/1024 | 0.8115 | 2.496 | above 2 |
| Dec daily ibm_fez (given) | ibm_fez | 677/1024 | 0.6611 | 1.289 | below 2, no violation |

## Slowness-root check, with numbers

Respark draw measured at about 3.3 microseconds, cond54 respark row about
19 microseconds, on this box. A 600-tick bank gains 75 respark rows, built
once per round: about 1.4 milliseconds total. The quantum feed is not a
training slowness root; batch pick stays O(1) indexing into the bank.

## A/B honesty

Door and recollection A/B with quantum feed on vs off is not measurable
from this lane without a serving checkpoint run, and no number is invented
for it. The measurable A/B is the training cond54 report-only arm
(unconditioned vs real vs mismatched vs content-keyed), which now includes
respark vectors in the bank. Gate contract unchanged.

## Still archived-only, and why

- QC67 per-shot counts live on Hugging Face, not in repo; the dice table
  is fetched sha-verified by workflows. Resparking uses in-repo receipts
  so every draw names a job ID.
- Legacy UNVERIFIED shots stay in the dice table lineage, named, never
  resparked and never promoted.
- New live QPU arms need Cory explicit review. None fired here; CHSH
  daily shape unchanged.
