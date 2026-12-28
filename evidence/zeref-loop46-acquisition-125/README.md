# Cycle 125 native loop46 acquisition receipts

The complete interpretation is [here](../../docs/ZEREF_LOOP46_ACQUISITION.md). Every `events.jsonl.gz` is the exact compressed append-only journal, `plan.json` is the locked split, and `summary.json` is the original result. The `audit.json` is an independently re-read chain/score-accounting receipt (not independent generation unless specifically stated). Native replay refers to the budget plan and weights SHA rather than duplicating the plan. None of this directory is training corpus.

These are local CPU pilots, not live deployment. Pin 58,224, verified exact weight SHA `c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00`. Torch 2.7.1+cpu, Python 3.12.16. Release archive SHA `2726d21c8dc4425aeb614260f6947185e3b15cecdf32d97bc85a5b7505defbc0`. No new QPU/device input. Simulated cond62 diagnostic is explicitly not a fresh measurement. No model binary is in this evidence folder; local sidecar hashes are recorded when saved.

| Receipt | Rows | Terminal head prefix | Scope |
|---|---:|---|---|
| pilot | 880 | 0fd86eced3fd | SGD, 128 paired updates, 640 interference, 64 verbatim cold replies |
| arms | 315 | cba56cb404e4 | Separate ordinary/fixed/adaptive/optimizer controls |
| dose-edge-reject | 518 | 88e768e1610e | Earlier backtracking attempt, 31/512 accepted, test never opened |
| dose-projected | 518 | 69ac6efcb965 | Interior projection, 512/512 accepted, test never opened |
| budget | 131 | 0619f0b23712 | Dev-locked hard depth, synthetic condition arms; only 24/128 updates accepted under old backtracking |
| bottleneck | 99 | 437b0a6aeb37 | One-dose frozen/rank/last/full/Hebbian/normalizer arms, spacing and context diagnostics |
| native-replay | 83 | e7a6e0566a8f | Full native depth and NLL parity, 16 exact-scored cold replies, existing copy/dictionary/door probes |
| budget-projected | 259 | 750cf18e5275 | Interior projected adaptive and independent fixed2; heldout condition tie, unmatched cost |
| calibrate | 3 | 1de6a4223a8f | Dev CDF calibration with frozen weights and new test split |
| retention | 1254 | 1ea563473a46 | Reproduced 512/512 teaching and 640/640 interference; persisted sidecars, 96 verbatim train-identity replies |

Historical source used the same native objective but the older guard-reject/backtracking implementation for pilot/arms/edge/budget and depth counters before the final active-row telemetry improvement. The final projected dose receipt uses the interior guard projection. Raw negative results and original fields are never rewritten. See documentation for narrow meaning of `comparative_claim` and `condition_useful` in raw summaries.

To audit an archived journal, decompress into a fresh disposable directory with the associated plan and summary:

```bash
mkdir -p /tmp/acquire-audit-pilot
cp evidence/zeref-loop46-acquisition-125/pilot/{plan,summary}.json /tmp/acquire-audit-pilot/
gzip -dc evidence/zeref-loop46-acquisition-125/pilot/events.jsonl.gz > /tmp/acquire-audit-pilot/events.jsonl
python -m scripts.zeref_acquire46_audit /tmp/acquire-audit-pilot
```

For other experiments use `python -m scripts.zeref_acquire46_verify_runs DIRECTORY`. Native replay audit requires its own directory plus the budget plan/summary and invokes `audit_replay` in `scripts.zeref_acquire46_native_replay`. No fitting is done by these auditors.

Reproduction uses a disposable extracted accepted checkpoint whose weights hash matches the pin. The current final source contains the root-fixed projected optimizer; earlier explicitly labeled backtracking attempts are historical measurements. Example:

```bash
python -m scripts.zeref_acquire46 CK /tmp/new-pilot --seed 20261228 --pairs 8 --doses 16 --wash 640
python -m scripts.zeref_acquire46_arms CK /tmp/new-arms --seed 20261229 --pairs 8 --doses 4
python -m scripts.zeref_acquire46_dose CK /tmp/new-dose --seed 20261230 --pairs 8 --doses 64
python -m scripts.zeref_acquire46_bottleneck CK /tmp/new-bottleneck --seed 20261231 --pairs 8 --doses 1
python -m scripts.zeref_acquire46_budget CK /tmp/new-budget --seed 20270102 --pairs 8 --doses 16 --independent-fixed2
```

The raw recorded journal is the authority on historical attempted/applied counts. Held-out arbitrary randomized identity-to-answer assignments were never trained. Train-only fit and cold zero-shot negative controls are different measurements; no independent recollection or wake claim.
