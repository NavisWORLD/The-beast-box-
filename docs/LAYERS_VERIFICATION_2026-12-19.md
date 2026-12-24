# Layers, backend, math, storage verification (2026-12-19)

Lane B finalization check. Main rechecked fresh at 7d16f5317a2f. Pin stays
50,864 (checkpoint 8eec342bd24d). No pin promotion, no gate change, no live
QPU, no Azure production change. Recorded quantum seeds only; simulator
output stays labeled SIMULATED; measured means fresh device input only.
Diary bb-7f9c2a03 and canonical bb-deada969 stay separate identities.

## HER54 math invariants

| Claim | Verdict | Evidence |
| --- | --- | --- |
| X54 = [X12 \|\| X42] | True | Appetite condition54 is state12 (12) plus a 42 slot complement (10 pairwise products, 5 second differentials, 15 action products, 5 squares, 5 landmark products, 2 exploration products), clipped to [-1, 1], length asserted 54. |
| \|N\| <= 1 | True for the Spark map, not for the oscillator | Spark N' = sin(PN + b) is bounded by \|sin\| <= 1 for any P and b. The HER54 oscillator internal state is not clipped: a local 5,000 step run reached max \|condition54\| 1.438. The Onyxx CNS projection clamps the first 12 values to [-1, 1] at the interface. Latest receipt max_abs was 0.371. |
| rho(P) = 1 | Only at rest | rho(P) = p, the activity gain. p = 1.0 at activity RMS 0.10, 0.8 at zero activity, 1.8 at 0.50, clamped to [0.5, 2.0]. Verified numerically: rho matched p to 1e-12 at p in {0.5, 0.9196, 1.0, 2.0}; max \|N\| over 2,000 driven steps stayed under 1. Latest Onyxx receipt: p = 0.9196, activity 0.0598, spark max_abs 0.287. |
| Bounded recurrence | True | Sin map bounded for any bounded coupling; contracting only when rho(P) < 1. Oscillator has leak terms and a soft energy penalty; energy is not hard bounded by its target (local run max energy 1.93 against e_target 0.074). |
| Heartbeat never learning | True in receipts | Onyxx tick 99 (2026-12-19T19:54Z) mode heartbeat, hebbian applied false, confusion residual halves per heartbeat cycle. Hebbian runs in study mode only. |

## Loops and receipts (2026-12-19, UTC)

| Layer | State | Evidence |
| --- | --- | --- |
| Onyxx | tick 99, chain_seq 98, heartbeat | zeref-onyxx-layer branch, meta generated 19:54:03Z, ledger verified true, simulated heartbeat sensorium, device_measurements false, attached simulated QVM receipt from diary tick 2105. |
| Appetite | tick 41, chain_seq 40, 36 heartbeat + 5 study | Separate ledger from Onyxx, so ticks diverge by design of the two schedules. Exactly-once is per ledger: consumed event ids and fingerprints persist in state; the same study event can be consumed once in each ledger. |
| Diary bb-7f9c2a03 | tick 2106 at 19:55:03Z | Recorded IBM ibm_marrakesh seed, growth on Rigetti QVM simulator labeled simulated. |
| Spark bb-deada969 | STALLED at tick 78798, last landed 03:11:33Z | See break below. Local-sim chain also stale (tick 38790, 2026-12-09). Runner jobs keep running and queueing; pushes cannot land. |
| Self-study | 51 ledger entries: 5 studied, 25 search_failed no_open_abstract, 17 narration_failed, 3 non_open_source, 1 unreachable | Latest entry 19:25Z topic bright, narration_failed, after the blocker topic finally moved. |
| Azure cloud sync | success 19:15Z | Scheduled sync to the azurequantumb0ab per-beast folder. Read-only status check only in this lane. |

## Break found and fixed in this PR

Spark ticks.jsonl on the zeref-spark data branch reached 104,856,408 bytes,
1,192 bytes under GitHub's 100 MiB per-file push limit. The next tick entry
crosses the limit, the push is rejected, the runner keeps ticking in its
clone, and the landed chain stalls (tick 78798 since 03:11Z) while
verify_chain re-reads the whole 104 MB file twice per tick.

Fix, additive only: segment rotation in scripts/zeref_spark_loop.py. The
active segment archives to ticks-NNNNNN.jsonl (renamed, never deleted or
rewritten) before crossing 32 MiB, a segments.json manifest records each
archive, the hash chain continues through prev_hash, and verification reads
only the active segment anchored on the last archived entry. The same
rotation covers local-sim ticks (49,865,173 bytes). Tail reads for the last
entry are bounded windows instead of whole-file reads.

Same shape, slower clocks, named not fixed here: onyxx-cycles.jsonl is
821,429 bytes at tick 99 with a 5 minute cron (about 2.4 MB/day at full
rate, 100 MiB in roughly 40 days); diary.jsonl is 3,738,636 bytes at tick
2106 (about 86 KB/day). Both need the same segment rotation before their
limits; neither is urgent today.

## Bridge

Railway cosmos-owner-bridge is down since 2026-11-23 and stays ignored per
Cory. The bridge pin sync check last failed 2026-12-05, as expected while
the bridge is down. Routes around it that verified today: GitHub Talk
(talk-to-zeref workflow, pinned checkpoint on a runner, successes at 19:55Z
and 19:56Z), the Pages live card and pin refresh workflows (success 18:31Z
and 18:47Z), and the page door. Still down with the bridge: owner door,
diary export, hybrid reviser. No plan fix pushed in this lane.

## Memory and storage bounds

| Layer | Total | Resident | Cap named |
| --- | --- | --- | --- |
| Diary chain | Append-only, unbounded | latest.json and state.json pointers | GitHub per-file limit on diary.jsonl (see above) |
| Study ledger | Append-only, 51 entries | Whole ledger read by selector | Same per-file shape, far from limit |
| Onyxx and appetite ledgers | Append-only | Whole cycles file read on publish | Onyxx needs rotation in roughly 40 days at full cron rate |
| Spark ticks | Append-only, 78,798 ticks | Active segment only after this PR | 32 MiB segment bound, archives kept |
| Browser IndexedDB mind | Cold association store has no count cap | Hot concepts 128, links 384, vocab 256 | Vocab and next-word maps trim by deletion with no cold spill; steps, tokenCount, observations cap at 1,000,000; browser quota is the real ceiling |
| Token infinity DAG | Content-addressed, repeat and concat fold structure | Bounded range reads, 16 MiB default | Lifetime caps exist: 1,000,000 nodes, depth 4096; in-memory store with JSON export, not wired as the live memory backend |
| Azure peers | Per-beast folder sync on azurequantumb0ab | Bounded sync payloads | beastcosmos and azurequantumb0ab stay isolated peers; no cross-peer fallback; read-only status only here |

Honest bound: unbounded-total with bounded-resident holds for the git
ledgers once segment rotation lands, and for hot/cold browser associations.
It does not hold for browser vocab (deleting trim at 256), token infinity
(node and depth caps), or any single jsonl file without rotation. Rate
limits yes; lifetime caps no is true only where named above.

## Learning rate accounting

| Knob | Value | Receipt |
| --- | --- | --- |
| Self-study slots | 6 cron slots/day (00, 14, 16, 18, 20, 22 UTC), 1 event per run, 3600 s cooldown, daily budget 12 | Ledger: 5 studied of 51 attempts; 0 studied on 2026-12-19 so far |
| Appetite cron | 6/day plus workflow_run after study | 5 study cycles of 41 |
| Onyxx cron | Every 5 minutes | Mostly heartbeat; heartbeat is not learning |
| Idle teachers | Every 4 hours, cap 24 per run (144/day ceiling) | Last run success 19:56Z, receipt artifact 303 bytes |
| Teacher distill mix | 15 percent fraction, 300 row cap per training mix | scripts/zeref_teacher_distill.py MAX_FRACTION and MAX_ROWS |
| Growing training | Every 4 hours, never the pin | Gate rejected the last candidate; pin unchanged |
| Lessons landed | lessons-006 grew 2,537 to 2,781 train rows on 2026-12-19; self-study TAUGHT rows total 5 | Merge commits on main today |

What actually limits the rate now is not slots, cooldown, or the gate. It is
source retrieval and narration quality: 25 of 51 attempts found no open
abstract, 17 failed narration, and the pinned mouth narration pass rate in
the growth receipt is 2 of 6 teacher reviews. More slots would mostly
produce more failed attempts until retrieval and narration improve.

## Backend workflow health (core set, last run 2026-12-19 UTC)

Success: CI and Product CI on main 19:53Z, appetite 19:53Z, Onyxx layer
19:53Z, Onyxx HER54 acceptance 19:37Z, auto-learn 19:37Z, self-study and
self-study-land 19:37Z and 19:38Z, idle teachers 19:56Z, diary watchdog
19:09Z, cloud sync 19:15Z, Talk 19:56Z, Pages live card, pin refresh, git
memory, brain parity. In progress or pending by design: diary loop,
growing, spark loop plus its queued successor, diary keep-alive.
Failures named: bridge pin sync (2026-12-05, bridge down, expected),
azure cosmos storage readonly proof (2026-12-10, stale branch proof),
private Cosmos growth scheduled failures today (18:32Z latest),
autonomous pulse scheduled failures today (18:21Z latest), CHSH daily IBM
batch failure 18:31Z, cloud sync failure 00:51Z recovered by 19:15Z.
HER54 marathon last ran 2026-12-16 success; publish-zeref-live last ran
2026-12-09 success. The repo carries about 500 workflow files; this table
covers the core loop set only.

## Any-size local model loading: backend bound (Cory steering 2026-12-19)

True version, stated plainly: there is no hard block on model size in the
math. Resident memory stays bounded; total model size is unbounded; speed
scales with size. A model larger than the resident budget runs in a slower
streaming mode, it is not blocked. Incompressible weights still cost their
full storage and bandwidth every pass; folding and generated weights only
help where structure actually repeats or is generated.

What the backend and export lane support today, with evidence:

| Support | State | Evidence |
| --- | --- | --- |
| Chunked weight files | Yes, coarse | scripts/zeref_onnx_export.py splits the fp32 ONNX into 45 MiB parts (CHUNK = 45 * 1024 * 1024) with per-chunk sha256 in manifest.json. Pin export: 96,773,022 bytes in 3 parts. Parts are transport chunks, not layer slices; reassembly still wants the whole blob resident. |
| Range requests | Not in the export contract | Manifest carries chunk files and hashes, no byte ranges, layer offsets, or per-layer entries a loader could fetch selectively. |
| Quantization variants | Not shipped | Exporter dtype is float32 only; inference engine records quantization None. An fp16 exporter exists only as open PR #1021, not on main, with no parity receipt landed. |
| Layer or slice streaming math | Partial | beastbox/atomic_compute.py streams deterministic generated weights in bounded chunks (1/2/4/8/16 bit) and says plainly it is not a loader for arbitrary pretrained weights. beastbox/token_infinity.py gives folded context with bounded range reads. Neither loads an arbitrary local model file. |
| Memory governor peak estimate | Not in backend | No peak-resident estimator in the export manifest (no per-layer bytes, dtype table, or activation estimate). Page lane owns the governor UI; it needs these numbers from the manifest. |
| Serialized generation, checkpoint before heavy work, warning gate, progress and cancel | Page lane (C2) | Backend duty is only to publish the manifest facts those controls need: total bytes, chunk map, dtype, layer table, peak estimate. |

Backend and export work needed so any-size loading is real, in order:
1. Manifest v2: per-layer name, shape, dtype, byte offset and length, so a
   loader can stream layer by layer or slice by slice and estimate peak
   resident bytes before starting.
2. Smaller, range-addressable chunks (or one file served with HTTP range
   support) so streaming does not require 45 MiB resident parts.
3. Quantized variants (fp16 first, then int8) exported beside fp32, each
   with its own sha256 and a parity receipt against the pin; a variant
   without a receipt is a different model, not a smaller copy.
4. External-data ONNX layout so weights live outside the graph protobuf and
   can be mapped or streamed instead of parsed whole.

Until 1 to 4 land, the honest claim is: chunked transport exists, bounded
resident streaming of arbitrary weights does not yet. The math supports it;
the export format is the missing piece. No model size is blocked by policy;
today it is bounded in practice by whole-blob reassembly.
