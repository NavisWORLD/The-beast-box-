# Rawrphos kit connecting logic

Owner direction, 2026-12-21: "define the logic that connects the hugging
face holds this info and guidelines the beast kit". This document is that
definition, and the files below are its implementation.

## The logic in one paragraph

The Hugging Face beast kit holds the info and the guidelines. GitHub holds
the implementation and the receipts. The kit is published under two names,
`phera-ra/Rawrphos` and `phera-ra/QC67_cosmo`, and they are the same kit at
the same head revision `b414724c627300c41b099dcc6853766d08fd27a4`, proven by
identical pinned file hashes between the kit `RELEASE_MANIFEST.json` and
GitHub `models/qc67/pins.json`. Guideline citations name Rawrphos. The
download pin stays on QC67_cosmo. Neither name is a second source of truth,
and neither head may move without owner approval.

## Who is canonical for what

| Question | Canonical source | Why |
|---|---|---|
| What does the kit claim, define, or limit? | Hugging Face kit at the pinned revision: `RELEASE_MANIFEST.json`, `FINDINGS.md`, architecture files, serving files | The kit is the info and guidelines holder |
| What does the beast system actually run? | GitHub code on `main` | Implementation lives here, with tests |
| What was proven, and when? | GitHub Actions receipts and artifacts | Receipts are dated, hashed, and reproducible |
| Which kit revision is trusted? | `models/qc67/pins.json` in GitHub | The pin is the one place a head move must be approved |
| What may be claimed in public? | The registry bound plus the label, then `docs/CLAIM_BOUNDARIES.md` | A claim without its bound is not a guideline, it is advertising |

Precedence rule: where kit docs and kit code disagree at the pinned head,
code and manifest hashes govern (registry RK-G35). Where a kit claim and a
GitHub receipt disagree, the receipt governs what GitHub may claim, and the
disagreement gets a registry row, not a quiet edit.

## The machine-readable registry

`models/qc67/guidelines/registry.json` is the connecting tissue. Every
guideline row carries:

- `id`: stable `RK-G` number, never reused
- `source.file` and `source.section`: the exact kit file and section the
  guideline comes from, at the pinned revision
- `source.sha256` and `source.hash_origin`: the file hash from
  `models/qc67/pins.json` when the file is pinned, otherwise `null` with
  `unpinned`, so an unhashed citation can never masquerade as a pinned one
- `claim`: what the kit says
- `bound`: what the claim does not establish, in plain words
- `label`: provenance label, one of MEASURED, DERIVED, SIMULATED, RECORDED,
  CARRIED, UNLABELLED, MIXED_SPLIT
- `status`: `implemented`, `partial`, `null`, or `dead`
- `consumer_github`: the GitHub path that consumes the guideline, or an
  explicit `none` with the reason

`models/qc67/guidelines/schema.json` is the JSON Schema.
`models/qc67/guidelines/validate.py` is the stdlib validator and drift
checker. `models/qc67/guidelines/test_guidelines.py` proves the validator
catches tampered hashes, moved heads, duplicate ids, missing bounds, and
manifest mismatches, all offline with injected fake fetchers.

Status meanings:

- `implemented`: a GitHub consumer exists and the guideline holds there
- `partial`: defined in the kit but unwired, unpinned, defective, or only
  partly adopted in GitHub; the bound says which
- `null`: the kit tested it and the result was null; the row exists so the
  claim cannot be revived without new evidence
- `dead`: the channel or source exists in the kit but does nothing; the row
  exists so nobody cites it as a sense, a feeling, or a capability

Current census: 36 guidelines, 7 implemented, 19 partial, 4 null, 6 dead.
The dead rows are arousal, phase, velocity, entanglement_score,
face_detected, and the companion Modelfiles. The null rows are the six
quantum injection points, the Hebbian kernel in a conventional transformer,
the entanglement kernel, and consciousness naming. Dropping dead or null
rows to make the census look healthier is exactly what this registry exists
to prevent, and a test guards the minimum counts.

## The flow

```text
HF kit guideline (file + section at pinned revision)
  -> registry row in models/qc67/guidelines/registry.json
  -> GitHub code and test that consume it (consumer_github)
  -> GitHub Actions receipt (drift workflow artifact, dated JSON)
  -> Onyxx page display (renders registry census and latest receipt status)
```

Display contract for the Onyxx page: show the pinned revision short hash,
the registry census by status, the latest drift receipt status and date,
and the dead and null counts with their names. Never show a guideline claim
without its bound and label. The receipt JSON
(`rawrphos-kit-drift-receipt.json`, schema
`rawrphos-kit-drift-receipt-v1`) and the registry summary are the only
inputs the page needs. Wiring that render into the page itself is a
separate change, kept out of this one to avoid colliding with page lanes.

## Drift check

`.github/workflows/rawrphos-kit-drift.yml` runs daily, on manual dispatch,
and on pull requests touching the pins, the registry, this document, or the
workflow. It:

1. Validates the registry offline against `models/qc67/pins.json`.
2. Runs the registry tests.
3. Fetches both HF repo heads and requires each to equal the pinned
   revision.
4. Fetches `RELEASE_MANIFEST.json` at the pinned revision from both repos
   and requires every pinned kit file hash to match `pins.json`. A file
   absent from the manifest is a mismatch. A unique-basename match is
   accepted and recorded as such in the receipt.
5. Uploads the receipt artifact either way.

Network behavior: bounded retry, 3 attempts with backoff, on HTTP 429, 5xx,
and network errors. If Hugging Face is unreachable after the bound, the run
fails closed with a receipt saying so. Unreachable is never reported as
matching. The checker is read-only: it never writes `pins.json` or
`registry.json`, and there is no auto-overwrite path anywhere in this logic.

## Update procedure for a kit head move

1. Owner approves the new head explicitly. No approval, no move.
2. One pull request updates `models/qc67/pins.json` (revision and file
   hashes), `registry.json` (revision, affected rows, census), and this
   document if the logic itself changed.
3. The drift workflow runs on that pull request and must pass against the
   new head before merge.
4. Merge only on a green board. After merge, dispatch the drift workflow on
   `main` and keep the receipt artifact as the landing proof.
5. Guideline rows whose source changed get re-read at the new head; a row
   that cannot be re-verified drops to `partial` with the reason in its
   bound. Rows are never deleted to hide a regression; a guideline that
   stops holding becomes `null` or `dead` with the evidence attached.

## What this logic deliberately does not do

- It does not pin or consume the orphan kit weights (`cosmos_born.pt`,
  `spark_cst.pt`, `phos_weights.pt`, `cosmos-cst.gguf`,
  `cosmos_born.meta.json`) or the orphan trainer
  `architecture/phos_grow.py`. Each entry is now documented explicitly in
  `models/qc67/orphans.json` with size, status ORPHAN_NOT_CONSUMED (or
  ORPHAN_TRAINER_NOT_RUN), label, and consumer none, and the drift receipt
  records each manifest hash at the pinned revision under
  `orphan_manifest_hashes`, failing closed if an entry goes missing.
  Pinning or consuming any entry still waits for its own owner-visible
  change (RK-G03, RK-G09). `beastbox/phos_grow_guard.py` is the GitHub
  guard contract for any future adoption: backup before overwrite,
  validation gate before atomic replace, rollback, rate limits kept
  (400 burst steps, 2000 new chars, 900 s poll), lifetime ceiling null
  (RK-G10).
- It does not adopt the kit temperature law into the Talk path (RK-G13).
  The law is consumed on the onyxx cycle receipt as `sampling_temperature`
  with entropy origin HER54 entropy54 nats / ln(54) DERIVED and
  introspection explicitly UNAVAILABLE; Talk sampling wiring is the
  remaining partial piece.
  revive any dead channel (RK-G14 to RK-G18), or cite the hardcoded
  `quantum_source` string as provenance (RK-G24). The manifest archive
  split governs quantum labels: IBM hardware labelled, legacy unlabelled,
  and Azure simulator stay three different things (RK-G23).
- It does not touch the creature pin, the promotion brake or veto, the
  diary chain, Azure, or any training workflow.
- It makes no consciousness claim. FINDINGS section 10 is registered as
  RK-G30: nothing in the kit is evidence about machine consciousness in
  either direction.

## Files

- `models/qc67/guidelines/registry.json`: the guideline registry
- `models/qc67/guidelines/schema.json`: JSON Schema for the registry
- `models/qc67/guidelines/validate.py`: validator plus drift checker
- `models/qc67/guidelines/test_guidelines.py`: offline tests
- `.github/workflows/rawrphos-kit-drift.yml`: scheduled and dispatch drift
  check with receipt artifact
- `models/qc67/pins.json`: the pin both sides answer to (unchanged here)
