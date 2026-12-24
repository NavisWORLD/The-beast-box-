# Instruct memory organ

Cory order 2026-12-21: use part of the repo to create a memory folder,
put a free instruct model in it, use it as memory, connect it, and
watch what occurs. The next problem is learning through pain.

This folder is that memory organ home.

## What lives here

- `manifest.json` names the model, license, hashes, kit guidelines,
  pain formula, corpus allowlist, and growth bounds.
- `LICENSE` is the Apache License 2.0 text for the model.
- `NOTICE` carries attribution and the honest storage bound.
- `model/` is where the whole model materializes at runtime:
  config, tokenizer, vocab, merges, and `model.safetensors`
  (269,060,552 bytes, SHA-256 in the manifest).

Weights are not committed to git history. 269 MB in every clone is
bloat, and the manifest says so plainly. The whole model lands in
this folder through the `zeref-pain-memory` workflow materialize
lane and is published as a GitHub release asset
(`pain-memory-smollm2-135m-v1`) for durability. That is the bound,
stated, not faked.

## Model

HuggingFaceTB/SmolLM2-135M-Instruct, revision
`12fd25f77366fa6b3b4b768ec3050bf629380bac`, Apache-2.0, served
locally as Ollama `smollm2:135m`. Role: TEACHER memory organ. It
embeds public corpus rows, retrieves under pain, narrates candidate
lessons in teacher voice, and reviews with exact first-line PASS.
It is not Zeref and never speaks as her. Pin 50,864 is unchanged.

## Connecting logic

HF Rawrphos beast kit guidelines (head `b414724`, guideline hashes
in the manifest) -> GitHub registry (`models/qc67/pins.json` alias,
`scripts/zeref_pain_memory.py`) -> pain signal -> memory retrieval
-> TEACHER narration -> deterministic screen and exact PASS ->
Hebbian fast-weight step -> gate bars unchanged -> Onyxx-shaped
receipt.

Kit guidelines followed: converted senses numbers only, freshness
gate at most 5 seconds with stale excluded, Hebbian bonds with
receipted delta, null-results honesty with a pain-off matched
control, quantum labels as provenance not performance, state
ladder bounded tanh, phos-grow rate limits with lifetime ceiling
null.

## Pain math

Pain P in [0,1], label DERIVED, measurable gaps only: novelty
`coverage_gap / (1 + familiarity)`, door or prediction miss, fresh
sensor surprise, recollection miss, gate gap. Relief
R = P_before - P_after. High pain retrieves memory and teaches.
Low pain forces nothing. No felt-pain claim, no consciousness claim.

## Corpus

Allowlisted public rows only: lessons-006 dialogue, dictionary
shelf entries, clean talk rows. Heldout is never loaded. Private
transcripts, guest threads, and credentials are never loaded.

Run it: dispatch workflow `zeref-pain-memory` with mode `ab`.
Receipts land as workflow artifacts with verbatim replies, pain
before and after, retrieved hashes, and Hebbian deltas.
