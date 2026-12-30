# Exact current-checkpoint recollection receipts

The Cycle 129 file was recovered byte-for-byte from public normal training
[run 52603492395, artifact 18185689048](https://github.com/NavisWORLD/The-beast-box-/actions/runs/52603492395/artifacts/18185689048),
created 2026-12-29T21:37:13Z. The ZIP digest was independently recomputed as
4e2e4fc0cdef10ba6b6797466ae04aaa4f72c272faa7c163c439a0d68c312837.
The exact 38,000-byte JSON is contained as a string, with SHA-256
2fb822ccac5eda7db625c36db8a031b18b2119cbe09fa2fca564b24cc0f630de.
Original CC-BY-SA-4.0 study attribution and all verbatim rows remain intact.

The candidate checkpoint matches production pin 59,504 and reported 320 real
optimizer updates. It had actual kept optimizer draws on the three taught
public topics (1, 1, 4), paired against three control topics, five forms each.
Native recall was **0/15 taught and 0/15 controls**. All rows were present and
scored; teacher, retrieval and senses were off. This is a bounded normal-round
lesson recall proxy, not independently demonstrated generalizable recollection,
and never a behavioral growth gate. Control definition prompts are held-out
and audited against known historical sources; other forms are round-excluded
only. All limitations remain in the unmodified receipt.

Future normal rounds publish exact, complete measured receipts to the
separate append-only `zeref-recollection-data` branch under
`evidence/zeref-recollection-pins/<checkpoint_sha256>.json`. The publication
step runs only after the existing measurement and artifact upload, verifies
accepted checkpoint identity, paired source/exposure, all verbatim scores,
summary denominators and differences, and never overwrites a previous
checkpoint measurement. Artifact provenance includes the workflow run,
attempt, artifact ID and ZIP digest. The public wrapper stores exact UTF-8
receipt bytes plus their hash; consumers must use a matching current pin and
must not relabel historical scores as current. Incomplete or missing
measurements stay in their original workflow artifact; no successes are invented.
