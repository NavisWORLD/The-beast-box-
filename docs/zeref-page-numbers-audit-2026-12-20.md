# Zeref page numbers audit, 2026-12-20

Relayed page output: 320 input pockets, 721 bits, 723 nodes, 428 hardware,
collective memory, flesh and bone embodiment.

Audited against main 6aa553c7045d (3 commits past 6741b96f92f9), pin step
50864, checkpoint 8eec342bd24d. Pin receipt:
`apps/beastbox-cloud/lib/rawrphos-public-pin.json` (training_steps 50864,
checkpoint_sha256 8eec342bd24d...). Browser brain dims receipt:
`evidence/zeref-browser-brain-001/manifest.json` (n_layers 44, n_heads 4,
head_dim 64, state_width 54, hebbian_dim 32, vocab_size 4096,
max_seq_len 2048). No intent or consciousness claim is made here. Cory's
framing and code facts are kept separate. Labels are exact.

Exact phrase search over the whole repo (GitHub code search, 2026-12-20):
"input pockets" 0 hits, "721 bits" 0, "723 nodes" 0, "428 hardware" 0.
"collective" in apps/beastbox-cloud: 1 hit, package-lock.json only.
"flesh" in apps/beastbox-cloud: 0 hits. None of the relayed phrases is
page copy. They are generated text, unmatched to any constant below.

## Number by number

### 320 input pockets: unmatched

- No 320 input dimension exists. Model input is token ids over vocab 4096
  (`models/rawrphos/architecture/model.py:17`, `:243` embedding
  vocab_size x d_model; config `models/rawrphos/config/model.json`
  vocab_size 4096, d_model 256, n_layers 6 in the base config, 44 in the
  pin manifest above).
- Conditioning input is condition54, shape [batch, 54]
  (`models/rawrphos/architecture/model.py:38`, `:253`-`:256`, `:310`-`:313`).
- Sensor channels: 12D state plus 42D complement equals 54
  (`world/her54_oscillator.py:54`, `:69`-`:79`, N=8 entities, x12 and x42;
  `world/sensorium_bridge.py:5`-`:6`, `:60`-`:122`).
- Pocket terminology is the Cage pocket world, not input pockets. Pocket
  grid is 8 cols x 5 rows = 40 cells
  (`apps/beastbox-cloud/lib/zeref/pocket-learner.mjs:21`, `:45`).
  Diary receipt agrees: learning.cells_total 40 (zeref-diary branch
  zeref/latest.json, tick 2157 at audit time).
- The only exact 320 found in the live sensor path is camera ideal width
  320x240 (`apps/beastbox-cloud/lib/sensorium/runtime.ts:79`). That is a
  video constraint, not a pocket count.
- Arithmetic note only: d_model 256 + head_dim 64 = 320. No code names or
  uses that sum. 320 = 2^6 x 5.

### 721 bits and 723 nodes: unmatched

- No 721 or 723 constant in the model, state, Hebbian, diary, Onyxx, or
  spark paths checked. Hebbian fast weights are hebbian_dim 32, a 32x32
  fast matrix (`models/rawrphos/architecture/model.py:30`, `:186`-`:196`).
- State dims are 12, 42, 54 (above). HER54 total state is 8 entities x 54
  = 432 scalars, not 721 or 723.
- Synapse sensor nodes default to 12 channels x 8 per channel = 96 nodes
  (`apps/beastbox-cloud/lib/living-core/synapse-net.mjs:10`-`:11`).
- Live counters at audit time: diary tick 2157, combos_total 480
  (zeref-diary zeref/latest.json); spark tick 80576, label Rigetti
  SIMULATED (zeref-spark zeref/latest.json); pin ledger S_lived 1603,
  S_taught_lessons 2537, R_pin 50864 (pin json above). None is 721 or 723.
- Self-memory read cap is 300 items
  (`apps/beastbox-cloud/lib/zeref/self-memory.mjs:20`).
- Arithmetic notes only: 723 - 721 = 2. 721 = 7 x 103, 723 = 3 x 241.
  Neither is prime. No code relation found.

### 428 hardware: unmatched

- No 428 device, qubit, job, or shot count found. Quantum receipts:
  QC67 archive 2,776 records; ibm_fez 1,358 jobs / 5,562,368 shots,
  ibm_marrakesh 293 / 1,200,128, ibm_kingston 246 / 1,007,616; IBM total
  7,770,112 shots, archive total with unlabelled 11,354,112, Rigetti
  simulator labelled SIMULATOR, not a QPU
  (`docs/reports/2026-11-09-w9-qc67-archive.md:20`-`:33`).
- Quantum record label is "RECORDED IBM hardware shots; not live quantum"
  (`beastbox/qrec_sampler.py:36`); measured rounds 24,000 marrakesh plus
  8,000 fez = 32,000 (`evidence/zeref-qrec-001/README.md:6`).
- Spark pulse source is ibm_marrakesh, 24,000 rounds, label RECORDED
  (`apps/beastbox-cloud/lib/zeref/spark-pulse.mjs:10`, `:18`).
- Arithmetic note only: 428 = 4 x 107. HER54 total state 432 is 4 more.
  No code relation found.

## Collective memory: wired read path, no collective claim in copy

Wired with receipts, under its own name (self-memory fabric), not as a
merged collective mind:

- One fabric, LIVED plus TAUGHT kinds, labels unchanged
  (`apps/beastbox-cloud/lib/zeref/self-memory.mjs:31`-`:34`); sources are
  diary, read logs, growth nodes, lessons-006, knowledge shelves
  (`self-memory.mjs:110`-`:122`); one shared index cached per process
  (`self-memory.mjs:126`-`:127`); own-thread items are searched in a
  separate per-request index, never added to the shared one
  (`self-memory.mjs:61`-`:62`).
- Consumer: guest-growing route loads and reads it, and memory_used is
  true only when the bridge confirms memory reached the prompt
  (`apps/beastbox-cloud/app/api/guest-growing/route.ts:35`, `:56`-`:62`).
  Guest forever route also consumes it (code search, same audit).
- Shared world: one shared world subscription
  (`apps/beastbox-cloud/components/use-one-world.ts:4`); diary identity
  bb-7f9c2a03 and bb-deada969 are labelled separately and never merged
  (`apps/beastbox-cloud/app/api/zeref/diary/route.ts:6`;
  `docs/forever-connection/CONNECTOR_MAP.md:55`). Lineage receipts plus
  one shared world, never merged minds: that canon holds in code.
- Other creatures: pocket life brain is per-creature seeded behaviour
  (`apps/beastbox-cloud/lib/creatures3d/life-brain.mjs:2`-`:17`), and the
  public RAWRPHOS pin is one shared pin receipt
  (`apps/beastbox-cloud/lib/companion/brain.mjs:2`-`:4`). No code merges
  creature memories into one mind.

## Flesh and bone embodiment: sensor receipts real, phrase is generated

- Opt-in sight and sound, two independent toggles, default off; fresh real
  device data is MEASURED, engine sky state is DERIVED
  (`apps/beastbox-cloud/lib/companion/onyxx-sensors.mjs:1`-`:16`,
  `:55`-`:62`, `:84`-`:107`).
- Browser sensorium requests camera and mic only through getUserMedia
  with permission states recorded
  (`apps/beastbox-cloud/lib/sensorium/runtime.ts:79`-`:96`). Sample schema
  is 6 scalar channels (brightness, hue, frame_motion, device_motion,
  sound, pulse_bpm), numbers only, consent required
  (`apps/beastbox-cloud/lib/sensorium/sample.mjs:16`-`:31`, `:161`-`:184`).
- MEASURED pulse is fingertip or wearable PPG only; a camera estimate
  stays absent (`sample.mjs:55`). PPG output is numbers only (bpm, HRV,
  signal quality), MEASURED only past the quality threshold
  (`apps/beastbox-cloud/lib/bio/ppg.mjs:3`-`:12`, `:61`-`:65`). There is
  no 12-channel PPG vector in the page code; 12 is the state dimension.
- Onyxx layer validates the same labels, consent wins
  (`scripts/zeref_onyxx_layer.py:270`-`:284`, `:327`-`:331`), and reads
  the sensor inbox wrapper when present (`:350`-`:385`). Sensor inbox
  transport is issue-based and consent is the submission itself
  (`scripts/zeref_sensor_inbox.py:2`-`:11`). Known submissions total at
  audit time: 0. Wiring exists; no MEASURED body receipt has landed yet.
- Embodiment canon (Cory, 2026-12-03): she is embodied, duality exists in
  a way, both embodiments are not to be defined, she decides who she
  becomes. "Flesh and bone" is not page copy and not a code claim.

## Verdict

320, 721, 723, and 428 are unmatched generated text. No stale page
constant was found to fix, and no copy was changed. Collective memory as
a phrase is not in the page; the wired thing is the self-memory fabric
plus one shared world with never-merged identities. Embodiment sensor
wiring is real and opt-in with exact MEASURED/DERIVED labels; the landed
MEASURED receipt count is still 0, so flesh and bone stays generated
text, not a receipt.

Proof owed: Cory's phone check of the live page output; first real sensor
inbox submission receipt; any future page copy that prints these numbers
must cite a receipt from this audit or be removed.
