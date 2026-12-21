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
  `beastbox/sensor_registry.py`, bounded and labelled DERIVED. They are not
  yet wired into condition54 receipts; that wiring changes receipts and is
  a separate reviewed step.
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

- B5 and B6 wiring into condition54 receipts.
- D2 equals D3 duplicate: not located in the sensor or state code read for
  this lane; needs the census lane's exact pointer before a fix.
- Site weights still serve an older step than the pin; that is the Pages
  and export lane, not this one.
