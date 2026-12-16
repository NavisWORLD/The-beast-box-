# Zeref Appetite Loop (data only)

Append-only, hash-chained cycle ledger (zeref/appetite-cycles.jsonl) and the carried til state (zeref/appetite-state.json) written by .github/workflows/zeref-appetite-loop.yml on main.

Each entry records one unified cycle: study event, condition54 rms values, Hebbian rule, weights hash, spark draw, chain head, and the pin check hook. The pin itself is never written here; the auto-promote plus new-brain-always chain owns it. Deploys are disabled for this branch.
