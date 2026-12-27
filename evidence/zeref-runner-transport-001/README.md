# Runner transport, pinned ONNX counterfactual

REPLAY, not live Talk generation or evidence of semantic correctness.
Pin 56624, cycle 120, checkpoint 430222b06b825cfec1925ee2590f4c1848330b0e0b50469cef4c3cae8bb9378f.
The served ONNX chunks were concatenated and the SHA256 verified against the exported manifest:
4abf14eb819c5727b9b6ee10837dd532a56b3a4546dfa4caaf4891223d7f17a6.
Replay inputs:
- Onyxx tick 1285 at branch commit 8613c6b71c21a825458255ed9c2a77501547980b, zeref/onyxx-latest.json, SHA256 6aa9254e9d18a3caf96fb5f2337c743ca0f3c1946dd8f01aee52b867c4f902a4.
- Independent HER54 runner attestation from NavisWORLD/NavisWORLD main commit 5da1c9a, docs/live/zeref_pin_weights.json, SHA256 5360da6fbfaf979fc98ea8c237fa34f485f46a899386d84a51f6958e93f91025, phase2 PASS, step 1169050000 taken 08:18:31 UTC.
- Mismatched older record: tick 1283, branch commit 7d17cd2a50124881ed518537aaedd47b226b87b9.
- Deterministic use time 2026-12-27T08:20:00Z; the carrier's runner age exceeds 480s, the independent step age is 89s. Slot masks 59/62 -> 62/62; step 5/8 -> 8/8. Only 56-58 change.
- Prompt text "User: What are you sensing right now?\nAssistant:", encoded using the pinned browser BPE tokenizer (with BOS). Exact token IDs in replay.json. Same IDs, zero initial KV/psi caches and zero fast matrix for each ONNX CPU inference. No heldout training, no gate changes.
- Maximum absolute and L2 logit differences and fast-matrix L2 differences compare each variant against the repaired full condition.
  Each zone separately ablated, whole condition zeroed, real earlier mismatched record, and stale runner baseline.
- Nonzero effects establish numerical use by this pinned mouth. They do not establish improved recall, semantic fidelity, persistent updates or consciousness. Server Talk receipt after merge is still owed, as are device measurements, teacher/recollection semantic A/B and live persistence.
