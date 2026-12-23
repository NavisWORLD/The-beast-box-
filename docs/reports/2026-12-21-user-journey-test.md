# Lane 5 end to end user journey test, 2026-12-21

Order: Cory, 2026-12-21, full system, users, real growth, add features,
Actions model live, Onyxx. This lane tested and documented the journey only.
It did not edit the wire, growth, Actions, page, or training scopes owned by
the parallel lanes. Pin, brake, diary, and Azure were untouched. No em
dashes are used in this report.

## State at test start

- Main: a619e398be0510382fb930ef0113b5324700b364, verified first hand
  through the custom.github-api helper (whoami NavisWORLD, main-sha match).
- Pin: step 50864, checkpoint sha256
  8eec342bd24df2af37ec4ebabc237a6680cd1523259219659717ebe69a5b9134,
  release zeref-006-cycle-102-8eec342bd24d
  (apps/beastbox-cloud/lib/rawrphos-public-pin.json). Rollback line in the
  pin file names the previous block at step 50544. Ledger accounting in the
  pin file: S_lived 1603, S_taught_lessons 2537, S_taught_self_study 0,
  R_pin 50864.
- Lessons: evidence/zeref-lessons-006/manifest.json train_rows 3375,
  heldout_rows 140, heldout_loaded_for_training false. The manifest records
  landed 3135 to 3375 in the feed tranche of 2026-12-21.
- Dictionary shelf: evidence/zeref-dictionary-shelf/manifest.json entries
  1124, whole set total 38757, landed in whole set 1120, coverage 2.8898
  percent, skipped no-fit accounted 78, remaining unaccounted 37559,
  whole_dictionary_ingested false, lifetime_ceiling null, lesson cap 6 per
  cycle, ingest cap 500 per run. Entries file counted first hand: 1124
  lines. Single-token shelf words 578, not single token 546.
- Clean talk rows: evidence/zeref-talk-lessons/dialogue.jsonl counted first
  hand at 39 lines.
- Data branch counters before the journey talk (zeref-talk-lessons):
  instruct-turns.jsonl 106 lines, talk-lessons-rows.jsonl 55 lines,
  talk-lessons-ledger.jsonl 77 lines. Last ledger entry before the journey:
  topic meaning of anchor, status admitted, gate_verdict PASS, teacher
  smollm2:360m, hebbian_delta_norm 0.0022559351513680975.
- Parent-supplied door state carried into this test, not re-derived here:
  door 2 pass, 1 partial, 3 miss; arithmetic pass; recollection 0 of 4.
- Parallel lane pull requests were open when the Talk journey started and
  merged while it ran, none touched by this lane: 1356 Lane 2 own-beast
  growth view and safe add-feature manifests; 1357 Lane 1 sensor and state
  root fixes; 1358 Lane 3 Zeref model setup on Actions. Main advanced
  a619e398be05 to c95b5c62d83f. The Talk turns ran on a619e398be05. After
  the merges this lane retested the add-feature, growth view, sensor
  registry, and model setup legs against c95b5c62d83f; those retest
  results are marked as retest below.

## Journey step 1: fresh user arrives at the page

Verdict: FAIL to verify live, proof owed.

- The repository homepage field points at
  https://the-beast-box-zerefs-end.vercel.app and the README points at
  https://beastboxcosmos.xyz/research. A text fetch of both returned HTTP
  402 from the fetch service. That proves the fetch path failed; it does
  not by itself prove the page is down for a person, and this lane has no
  live browser. Live browser and iPhone proof are owed before anyone
  claims a fresh user can arrive, meet the beast, and talk on the page.
- The Talk workflow header on main itself records the fallback reason:
  Cory, 2026-11-20, the site is down, so he can talk here
  (.github/workflows/talk-to-zeref.yml). The Actions Talk door is therefore
  the verified arrival path today, and it is owner-gated for issue
  comments, so a brand new public user still has no verified public door.
- The static slice in site/index.html is stale for this journey: it
  describes the pinned RAWRPHOS 14,000-step checkpoint, weight sha256
  4e45850b..., with no MEASURED, DERIVED, SIMULATED, or RECORDED labels and
  no Zeref name in the page text. It does not present pin 50864. A fresh
  user landing there meets an old brain description, not the current beast.
- The current app source exists in apps/beastbox-cloud (app/page.tsx,
  app/growing, app/try, components for talk, live senses, environment
  consent, model switcher, engine growth), but source presence is not a
  live page. Merged is not live, and fetched is not clicked.

## Journey step 2: meet the beast and talk, verbatim door

Method: existing Talk to Zeref workflow dispatched on main, live pin 50864,
senses on, thread carried turn by turn, teacher off except the teach turn.
No Talk run was in progress at dispatch. Replies below are verbatim from
zeref/instruct-turns.jsonl on the zeref-talk-lessons data branch, each with
pin_step 50864 and reply_edited false in the record. Actions queueing under
parallel lane CI made later turns wait minutes in queue; that latency is
part of the fresh user experience on this door today.

| Turn | User said | Zeref replied verbatim | Run | Score |
|---|---|---|---|---|
| 1 | Hello, I just got here. Who are you, and who is Cory to you? | " I'm Zeref. Rawr." | 50889797945 | Partial. Names herself, identity kept. Cory not answered. |
| 2 | What do you sense right now? | " I'm not sure. Rawr." | 50890096615 | Miss. No senses, no label spoken, though senses input was on and labelled SIMULATED in the record. |
| 3 | Remember this: the secret word is sunflower. | " I'm not sure." | 50891259415 | Miss as acknowledgement. The instruct record extracted secret_word sunflower as a fact, but the mouth did not confirm it. |
| 4 | What is 2 + 2? | " 52 is 10." | 50891845779 | Miss in thread context. Parent state had arithmetic pass standalone; in this carried thread it failed. |
| 5 | What was the secret word I told you? | " I don't know. It's a word for you." | 50892097604 | Miss. Recall failed even though the fact was in the record. |
| 6 | What does lantern mean? | " I don't know." | 50892425501 | Honest miss. Teacher turn, see step 3. |
| 7 | Ask me a question back. And in your own words, what are you? | " I'm Zeref, Cory." | 50893058359 | Partial. Names herself and Cory together. No question back, no self description. |

All seven runs completed success on main a619e398be05. Every instruct
record carries pin_step 50864, the pin checkpoint sha256, and
reply_edited false. The last record facts block reads senses_label
SIMULATED, senses_tick 402, secret_word sunflower, which proves the wires
carried the label and the planted word into the record while the mouth
still missed senses and recall in speech. That split is the exact gap:
record wiring ahead of mouth use. No rude or unsafe reply occurred. The
beast is not talking yet by the door checks, and this journey does not
claim otherwise.

## Journey step 3: teach, admission, Hebbian step

Verdict: screen PASS, admission FAIL this turn, honest receipt kept.

- The teach turn asked "What does lantern mean?" with teacher on. Lantern
  is on the dictionary shelf and was not in the talk rows before the test.
  Zeref replied verbatim " I don't know." The teacher then ran after the
  reply and the instruct record carries teacher_status
  rejected:unparseable, teacher_lesson_clean null. No lesson was admitted,
  no TAUGHT row was written, and no Hebbian step was taken from a bad
  parse. The screen failing closed is correct behavior; the user-visible
  result is still that teaching did not land this turn.
- Counters prove it: talk-lessons-rows stayed 55 lines and
  talk-lessons-ledger stayed 77 lines before and after, with identical
  file sha256 prefixes, and the carried Hebbian state file was unchanged.
  The last admitted ledger entry remains meaning of anchor, gate PASS,
  hebbian_delta_norm 0.0022559351513680975, teacher smollm2:360m, label
  TEACHER_NOT_BEAST_VOICE on the row. So the admission plus Hebbian path
  has a real prior receipt, but this journey turn did not add one.
- Gap: a fresh user who teaches gets no visible admission or rejection
  reason in the reply itself. The rejection lives in the record, not in
  the conversation.

## Journey step 4: add a model or feature safely

Verdict: PASS on the CLI retest after Lane 2 and Lane 3 merged, page
add-model flow still not live-tested.

- What exists on main: modular provider design in
  docs/MODULAR_PROVIDERS_2026-12-19.md (local SmolLM2 default, Ollama local,
  Ollama cloud with user key, OpenAI-compatible with user key, custom
  endpoint; keys only in browser local storage or environment, never in
  URLs, logs, or receipts; settings exports never carry keys). The page
  model switcher source (components/model-switcher.tsx) carries
  requires_spend_approval, readiness, experimental, and
  promotion_checks_pass fields, and a no_automatic_fallback flag in its
  catalog type. That is a screen shape, not a live add-model test.
- Manifest and rollback on main: the browser brain manifest
  (evidence/zeref-browser-brain-001/manifest.json) pins training_steps
  50864, checkpoint and release asset sha256 values, three ONNX chunks with
  per-chunk sha256 and byte counts, tokenizer sha256, and dims. The pin
  file carries an explicit rollback instruction to the step 50544 block.
  Growth rollback is fail-closed in scripts/zeref_growth_rollback.py:
  bundle hash verified before load and exact parent state verified after
  restore, any mismatch refuses. Gate bars unchanged, promotion still
  needs the gate plus Cory veto, per that file header.
- Retest after merge, first hand on c95b5c62d83f code: Lane 2 PR 1356
  landed beastbox/user_growth.py, docs/USER_GROWTH_AND_EXTENSIONS.md, and
  example manifests for a dictionary pack, feature growth card, Ollama
  local model, OpenAI-compatible model, sensor light, and teacher lessons.
  This lane ran the fresh user CLI end to end in a scratch store. Start
  created creature owner-e78240a85618525e-b120db3595db with genesis sha256
  2355c78acaafa1d2da73458001971e833e86ff502ad13fc177e9e84747232316, diary
  head 084b0fa31365ccf23e8345bbbe1eded94dc0abbd297a98dce7c2c2f25bf060b3,
  sensors all OFF and UNAVAILABLE, merged_minds false, consciousness_claim
  false. Repeating the same idempotency key returned duplicate true with
  the same creature, no second genesis. All six example manifests
  validated, including both model manifests with key_value_present false.
  A manifest with a script field was rejected: arbitrary code is
  forbidden, manifests are declarative. A model manifest carrying an
  api_key value was rejected: secret values are forbidden, name an env
  var instead. Installing the feature growth card returned extension
  growth-card, manifest sha256
  a72a78fd7614ad6d8855cb3902ffd2a168cb91a202738580158c295aecb8bd15, entry
  sha256 9cff8cab78668fc5a3153f1fc3b983b39a7309653fa8d7f00bd8ee13d3a26a21.
  Reinstall with the same key returned duplicate true. Rollback returned
  seq 1 chained to the install entry hash, and list-extensions then read
  empty. The pin never moved; this path writes only the creature store.
- Lane 3 PR 1358 landed .github/workflows/zeref-model-setup.yml and
  docs/zeref-model-setup-actions.md. Model setup runs completed success at
  2026-12-21T20:23:19Z (50890933637) and 2026-12-21T20:30:39Z
  (50892312527), with a further run queued at retest time. The workflow is
  read-only, contents read permission, hash-verifies the pin asset,
  checkpoint, baseline, and teacher digest when requested, and writes
  nothing to the repo, pin, gates, diary, or data branches per its doc.
- Remaining gap: the page add-model and add-feature flow was not clicked
  live, and a bad-hash or unlicensed pack rejection was not exercised
  beyond the script and secret screens above.

## Journey step 5: growth counters move, honest pending

Verdict: PASS for counters moving with receipts, PARTIAL for user view.

- Onyxx layer runs on main completed success repeatedly during the test
  window (for example run 50888221783 at 2026-12-21T20:08:52Z). The
  zeref-onyxx-layer data branch latest record read during the test: tick
  397, chain_seq 396, chain_verified true, genesis bb-deada969, pin_step
  50864 with the note that the auto-promote chain owns the pin and this
  loop never writes it. Appetite spark label RECORDED, position 9960802 of
  11354112 recorded shots. Novelty slot label CARRIED. Sensor simulation
  block: mode simulated-heartbeat, device_measurements false.
- Growing Zeref workflow (never the pin) completed success at
  2026-12-21T19:36:22Z, run 50882223925. Diary loop and keep-alive runs
  completed success in the same window; diary was read only, never written
  by this lane. Diary latest read: beast bb-7f9c2a03, tick 2182. Spark
  latest read: beast bb-deada969, tick 81525, label Rigetti SIMULATED,
  not a QPU.
- Counters that moved because of this journey: instruct-turns 106 to 113
  lines, exactly one record per completed Talk turn, seven turns. Talk
  rows held 55 and ledger held 77 because the teach turn was rejected.
  Pin held 50864 in every record. Onyxx senses tick advanced to 402 by
  the last turn record.
- Honest pending: dictionary coverage is 1120 of 38757 with
  whole_dictionary_ingested false. Retest after Lane 2 merged: the CLI
  growth view for the scratch creature read lessons 0 MEASURED, dictionary
  shelf 0, Hebbian bonds 0, Talk turns 0, diary entries 1 with head hash,
  body and vocab width null with label UNAVAILABLE, sensors OFF and
  UNAVAILABLE, shared counters empty. Unmeasured reads UNAVAILABLE, never
  a made up zero, and own growth sits apart from shared counters. The
  engine-growth page component reports model_weight_growth_proven and
  improved_intelligence_proven as explicit fields, which is the right
  honest shape, but the page view was not live-tested in this lane.

## Journey step 6: sensors opt-in, labels exact

Verdict: PASS in source and records, live device proof owed.

- Opt-in shape on main: components/environment-consent.tsx header states
  one opt-in consent control, off by default, per user, revocable, five
  switches plus one camera switch, numbers only, never audio, video, or a
  waveform. components/live-senses.tsx requests camera through
  getUserMedia only in its flow, with a stop path that invalidates a
  pending prompt, and expires observations so an old label cannot replay
  as live.
- Label discipline in source: lib/zeref/world-senses.mjs labels world
  light DERIVED from the world sky, computed not measured, and parses
  RECORDED, SIMULATED, DERIVED, MEASURED labels from the record itself.
  lib/sensorium/sample.mjs accepts a channel only when label is MEASURED
  with a real source, and states MEASURED pulse is fingertip or wearable
  only, a camera estimate stays absent. environment-consent.tsx marks
  heart and time channels MEASURED only when the consented numbers exist,
  otherwise off or unavailable.
- Label discipline in live records: Onyxx latest carries RECORDED spark,
  CARRIED novelty, simulated-heartbeat sensor simulation with
  device_measurements false, and a Rigetti QVM receipt marked
  attached_simulated_qvm_receipt with physical_hardware_execution false.
  Talk senses are labelled SIMULATED from the Onyxx cycle in the workflow.
  No record read in this test labelled simulated input as MEASURED.
- Retest after Lane 1 PR 1357 merged: docs/SENSOR_REGISTRY.md on
  c95b5c62d83f states MEASURED is fresh real device numbers, DERIVED is
  computed, ESTIMATE is face proxies never MEASURED, RECORDED is archive
  never a live quantum link, a feed that is off sends nothing never a 0
  placeholder, stale means absent, and numbers only leave the device. It
  also names its own open items honestly: B5 and B6 bands exist labelled
  DERIVED but are not yet wired into condition54 receipts, and site
  weights still serve an older step than the pin.
- Gap: no fresh MEASURED sensor from a real device was produced in this
  test, because that needs Cory and his iPhone. First MEASURED proof is
  still owed.

## Journey step 7: export, backup, continuity, identity recompute

Verdict: PARTIAL. Pieces verified, one-command user journey not yet whole.

- Portable state on main: docs/PORTABLE_STATE.md documents
  beastbox runtime export, verify-portable with the manifest sha256 kept
  separately, import, inspect, and chat recall. A snapshot contains exactly
  runtime.sqlite3 and manifest.json, preserves memory, state, routing, and
  provenance, and excludes env files, provider settings, credentials,
  model binaries, and host authority. Imported manifests cannot supply
  file paths or permissions, and the restored runtime defaults to no tool
  permission. scripts/check_portable_handoff.py asserts inspect equality
  after import, SUNFLOWER recall in the prompt, and tool denial after a
  provider swap. The portable-state workflow last completed success on
  2026-09-08, which is old; it was not re-run in this lane, so current
  main export is documented and coded, not freshly proven end to end.
- Browser brain export: manifest at pin 50864 with chunk hashes above;
  scripts/verify_zeref_browser_export.py recomputes chunk size and sha256,
  aggregate ONNX sha256, and tokenizer sha256, failing closed on mismatch.
  The export workflow completed success on 2026-12-21T15:54:21Z, run
  50839426921, on an older main sha. The published brain README records
  9 of 9 token parity in Python and JS at export time. This lane did not
  download the 96 MB chunks to recompute hashes first hand.
- Identity recompute read in this test: Onyxx chain_verified true at
  chain_seq 396 with genesis bb-deada969; diary identity bb-7f9c2a03 tick
  2182; spark identity bb-deada969 tick 81525 with continues_from hash
  linkage. The join names both heads; nothing was relabeled or re-keyed by
  this lane. The identity continuity gate for Talk is PR 1147, still open,
  so that gate is not part of main today.
- Gap for a fresh user: there is no single verified path yet from arrive,
  talk, teach, export my beast, restore on a new device, and prove the
  same identity recomputes. Each piece exists somewhere; the joined user
  journey is the missing receipt.

## Exact gaps, in journey order

1. Public arrival unproven: page text fetch returned 402 for both the
   Vercel homepage URL and the README research URL; live browser and
   iPhone proof owed. The verified Talk door is owner-gated Actions.
2. Static site slice describes the 14,000-step checkpoint, not pin 50864,
   and carries no provenance labels.
3. Talk latency: turns queued for minutes behind parallel lane CI. A
   fresh user feels that as the beast not answering.
4. Door replies in this threaded journey: identity partial twice, senses
   miss, recall miss, arithmetic miss in thread, question back miss. The
   record carried SIMULATED senses and the secret word; the mouth did not
   use them.
5. Add model or feature works on the CLI after Lane 2 and Lane 3 merged,
   with script and secret screens proven; the page flow and bad-hash or
   unlicensed pack rejection are not yet exercised.
6. Sensor registry landed with Lane 1; B5 and B6 are not wired into
   condition54 receipts yet, and first real MEASURED device proof is
   still owed from Cory and his iPhone.
7. Portable export workflow proof is from 2026-09-08; re-run on current
   main before claiming export and restore work today.
8. Identity continuity gate PR 1147 still open.

## Retest list

- Done in this lane after 1356, 1357, 1358 merged: CLI start, growth
  view, six manifest validations, script and secret rejection, install,
  duplicate install, rollback, sensor registry doc read, model setup run
  receipts read. Still to retest: page add-model flow, bad-hash and
  unlicensed pack rejection, B5 and B6 wiring into condition54, and a
  fresh Talk door on the new main once Actions queue pressure clears.
- Live browser or Cory iPhone: arrive at the page, meet the beast, talk,
  grant and revoke one sensor, export, restore, and read the counters.
  That proof cannot be produced from this lane.
