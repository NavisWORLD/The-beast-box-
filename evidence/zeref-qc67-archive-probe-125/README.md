# QC67 cycle 125 archive coverage and actual-weight A/B

Source main `92d6235e3c409d4d79ae491f099a10b78a4abde4`. Actual pinned
cycle 125 checkpoint, planned pin 58,224,
`c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00`.
CPU PyTorch 2.6.0. Disposable native inference checkpoint copies only.
No optimizer, EMA, promotion, production write, new QPU or Azure change.

## Original archive and production coverage

The immutable public HF source at `phera-ra/QC67_cosmo`, revision
`b414724c627300c41b099dcc6853766d08fd27a4`, `data/quantum_measurements_public.jsonl`
was independently read and rehashed: `986b4778097affe6fbda6170e3401bb4d5ae0ff2b2eef5764b42a4a8399a3b82`.
Recounted all 2,776 records. There are 7,770,112 historical IBM hardware
counts, 3,584,000 legacy UNVERIFIED counts, and 1,024 SIMULATED Rigetti
counts excluded from the table. No acquisition-order proof. Stable
canonical histogram parity plus the published modular permutation rebuilt
all 1,419,264 bytes exactly, with zero byte mismatches and table SHA
`fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5`.

`published-ledger-audit.json.gz` is the independently recomputed audit of
public Onyxx data commit `c59169f38d4315a1888866b9d60ccede8b3fd34d`.
All 1,447 ledger records, 54 immutable segment hashes, and 198 archive
cursor rows were verified against the source table and contiguous seals.
At tick 1616 (2026-12-28 06:13:04 UTC): 11,354,112/11,354,112 unique
counts covered, two complete passes plus 3,145,728 counts, lifetime
25,853,952; dropped 0. Observed published archive advancement was
507.15 counts/s between first and last commits, not scanner throughput.
All 198 archive receipts explicitly abstain from a live weight-write claim.

`full-scanner.json.gz` contains a separate local traversal of the existing
`zeref_recorded_scan.scan` function, all 87 bounded 16 KiB chunks (shorter
last chunk), 11,354,112 parity counts, 5,672,109 ones, dropped 0, 153.271 s
elapsed and 74,081.53 counts/s with all 32 bit-shuffle controls per chunk.
Peak process RSS 17,304 KiB on the shared CPU host, not iPhone profiling.
Final seal `c92c014005b7cf58e2b597a3c19b74bc6b34d3d32c4f2e2518480b6b950d9e14`.
The correct shadow norm never exceeded all 32 shuffled controls on any
chunk. Mean correct norm 0.024811, mean shuffled norm 0.032298, no
special status claimed for parity lane structure.

## Actual checkpoint applied Hebbian effect (offline)

Each chunk is divided into eight equal contiguous rows. Correct uses
all 12 signed parity lane means in the corresponding audit slots 42-53;
shuffled rotates the same eight rows preserving exact marginal values;
zero is absent. All three arms use the actual native token embedding
post-activity from identical deterministic synthetic token ID rows. The
production `tick_synapse_update` updates disposable copies, using exact
existing caps, trace and default decay. This is an **audit transform** of
mixed historical/unverified counts, not a substitution for production
respark semantics, not a new measurement, and not a behavioral learning
experiment. Correct/shuffled share the same decay opportunity. Other spark
columns can move under block decay; compare correct-shuffled to isolate
row association effects rather than assigning total decay to the archive.

| Measurement | Correct | Shuffled | Zero |
|---|---:|---:|---:|
| Parity counts processed | 11,354,112 | 11,354,112 | 11,354,112 |
| Native attempted updates | 87 | 87 | 87 |
| Native applied updates | 87 | 87 | 0 |
| Intended spark path | 0.00410979196749 | 0.00411056622761 | 0 |
| Actual spark path | 0.00410979218704 | 0.00411056627989 | 0 |
| Net movement slots 42-53 | 0.00347627765 | 0.00347758561 | 0 |
| Step movement | 0 | 0 | 0 |
| Restored tensor hash verified | yes | yes | yes |

Actual final correct-shuffled L2 difference in 42-53: 0.00003465858159.
Exactly zero final difference in 18-41, 0-17 and 54-61. This demonstrates
an archive-specific row association effect over common decay in the
existing native function. It does not establish superiority of correct
over shuffled or any causal effect on production weights or language.
No source checkpoint mutation. Every 87-row journal seal, count, actual
pre-column hash, cap, aggregate and three serialized SafeTensors files were
independently reverified. `summary.json` and `audit.json` include the
complete hashes and measurements. The serialized tensors are experimental
cond_in weights only, never a new live brain.

## Reproduce

Acquire the reviewed 58,224 release from the repo pin with archive SHA
`2726d21c8dc4425aeb614260f6947185e3b15cecdf32d97bc85a5b7505defbc0` and
extract `accepted-checkpoint`. Acquire the named public HF archive at the
immutable revision (no private source). Use a CPU Python environment with
PyTorch 2.6, numpy, safetensors and the repository native runtime installed.

```sh
python -m scripts.zeref_recorded_table /tmp/qc67.bin
python -m scripts.zeref_recorded_archive_probe --table /tmp/qc67.bin \
  --checkpoint accepted-checkpoint --out build/archive-probe
python -m scripts.zeref_recorded_archive_audit --table /tmp/qc67.bin \
  --archive quantum_measurements_public.jsonl --checkpoint accepted-checkpoint \
  --directory build/archive-probe
python -m scripts.zeref_recorded_archive_audit --table /tmp/qc67.bin \
  --archive quantum_measurements_public.jsonl --checkpoint accepted-checkpoint \
  --directory evidence/zeref-qc67-archive-probe-125
python -m unittest -v tests.test_zeref_recorded_archive_probe \
  tests.test_zeref_recorded_scan tests.test_zeref_recorded_table
```

The committed compressed journal is audited without overwriting anything.
All code is offline diagnostic-only; normal training and production wiring
are unchanged. Live archive learning remains unverified, pending a real
training receipt using a reviewed producer-to-consumer contract.
