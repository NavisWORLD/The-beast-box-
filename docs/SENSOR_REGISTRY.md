# Sensor registry and conventions

Canonical table: `beastbox/sensor_registry.py` (`REGISTRY`). Every channel
row names its formula, bounds, label, producer, consumer, and stale rule.
This doc is the human summary; the code table is the source tests check.

## Conventions

- Labels: MEASURED is fresh real device numbers. DERIVED is computed from
  engine state or other channels. ESTIMATE is face proxies, never MEASURED.
  RECORDED is recorded archive outcomes, never a live quantum link.
  SIMULATED and ABSENT mean exactly what they say.
- A feed that is off sends nothing, never a 0 placeholder. A real measured
  0 (silence, darkness, no pitch found) is data and stays 0.
- Every channel is bounded. The sensor inbox validator
  (`scripts/zeref_onyxx_layer.py`, `CHANNEL_RANGES`) rejects a whole summary
  when a value sits outside its producer range, same as a string payload.
- Stale means absent. Inbox wrappers older than 900 seconds and lived
  samples older than 30 seconds may not be claimed as current perception.
- Numbers only leave the device. No image, audio, or transcript rides a
  sensor summary.

## What changed 2026-12-21 (lane 1)

- HER54 state is tanh bounded after every step, so x12, x42, and
  condition54 stay inside (-1, 1). Receipt shape and fields are unchanged.
- Spark scalar branch carries a mean-bias drive term, `sin(p*N + drive)`.
  A zero start was a fixed point and the scalar stayed dead at 0.0; legacy
  snapshots revive on the next tick.
- Inbox ranges enforced for sight, sound, and world channels.
- B5 game band and B6 world band producers exist in
  `beastbox/sensor_registry.py`, bounded and labelled DERIVED. The night
  lane below wired them into condition54 receipts.
- Growable serving: `widen_condition54` serves a 54-slot producer vector to
  a grown body past 42 (state_width above 54) with zero padded DERIVED new
  slots, function preserving until training wakes them. Widths below 54
  are rejected, never truncated.
- Confused feeling math: `lived_events.confused_score`, 50 per trigger
  capped at 100, DERIVED, opt-in only. The face feelings block keeps
  confused null because a camera proxy cannot turn it on.
- Dice label strictness: `world/recorded_dice.py require_recorded_table`
  refuses the RECORDED label for any table that does not hash to the pin.
- Rawrphos alias recorded in `models/qc67/pins.json`: same kit, same head
  revision, same hashes as QC67_cosmo, which stays the canonical pin.
- Config defaults: `config.example.json` matches `RuntimeConfig` defaults
  field for field; a lane test pins that equality so they cannot drift
  silently.

## Still open, named honestly

- Site weights still serve an older step than the pin; that is the Pages
  and export lane, not this one.

## What changed 2026-12-21 night (sensor wires lane)

- B5 game and B6 world DERIVED bands are wired into condition54 receipts:
  `condition54_bands_receipt` in `beastbox/sensor_registry.py` produces the
  `condition54_bands` block carried by the appetite cycle record and chain
  payload, the onyxx cycle record, and the world tick hash-chained receipt
  (B5 from the applied action, B6 from the field differential). Bounds are
  [-1, 1], label DERIVED. A missing game batch, or input older than 30
  seconds, records ABSENT with values null and stale named; stale or
  missing input never becomes a zero vector. A genuine zero differential
  or zero event batch on fresh input stays zero.
- D2 equals D3 duplicate resolved as a documented duplicate with an exact
  pointer: raw D2 = phi*E/c^2*1e17 and raw D3 = phi*E in
  `beastbox/signal_fusion.py` `source_from_legacy_physics12`, so
  D2 = D3 * 1e17/c^2 and the normalized channels are identical for E in
  [0, 1]. The registry row `legacy_physics12.D2_D3`, the
  `D2_D3_DUPLICATE` constant, and the fusion source provenance name it.
  Values and mask are unchanged; dropping or masking a channel would
  change fusion projections and needs its own receipted behavior change.
- Temperature law (kit RK-G13) is consumed on the onyxx cycle receipt as
  `sampling_temperature`: q = clamp(entropy, 0, 1), calm =
  -0.10 * (clamp(introspection, 0, 1) - 0.5), T = clamp(base +
  (q - 0.5) * 0.36 + calm, 0.30, 0.95). Entropy origin is defined: HER54
  entropy54 in nats divided by ln(54), DERIVED. Introspection has no
  GitHub origin and is explicitly UNAVAILABLE, contributing calm term 0,
  never a fake 0.5. A genuine 0.0 entropy stays q = 0.0. Input older
  than 5 seconds is stale, excluded, and returns UNAVAILABLE with
  temperature null. Sampling temperature only, never the model forward
  pass, and no perception claim.
