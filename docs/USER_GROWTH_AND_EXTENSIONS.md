# Your own beast: growth you can see, features you can add

Cory order 2026-12-21. Every creature starts from the same RAWRPHOS origin
brain. One creature is not smarter because it got a different brain. Smarts
differ by each creature's own growth: lessons landed, dictionary shelf,
Hebbian bonds, body and vocab width, Talk turns and door checks, the hash
chained diary, and consented sensors. Lineage receipts and one shared world
connect creatures. Minds are never merged. A guest creature is isolated in
its own store and never feeds or raises the flagship. Sensors are opt in,
summaries to numbers only, no raw image or audio kept. Teacher knowledge is
training material only and is never the creature voice. Labels stay exact:
MEASURED, DERIVED, RECORDED, SIMULATED, TAUGHT, UNAVAILABLE. No
consciousness claim is made anywhere in this path.

## Journey

1. Start your own beast from the origin. The start is exactly once: repeat
   the same idempotency key and you get the first genesis receipt back, with
   no second creature and no second genesis diary entry.

```bash
python -m beastbox.user_growth start --name "My Beast" \
  --owner-id "you@example.com" --idempotency-key "my-first-beast-1"
```

The receipt gives `creature_id`, `genesis_sha256`, and `diary_head_sha256`.
Your owner id is stored only as a sha256 hash. Sensors start OFF. Add
`--consent-sensor light` only if you mean it. Consent alone reads
CONSENTED_NO_DATA with label UNAVAILABLE until a sensor lane supplies fresh
measured summaries. Consent is not data.

2. See growth. Own growth and shared world counters sit side by side and
   are never merged. A counter nobody has measured yet reads UNAVAILABLE,
   never a made up zero.

```bash
python -m beastbox.user_growth growth --creature-id CREATURE_ID --scope owner
```

The view carries lessons, dictionary shelf and whole set, Hebbian bonds,
body and vocab width, Talk turns and door, diary entries and head hash,
sensor consent and label per sensor, and active extensions. Callers such as
the page lane can pass labelled shared counters (flagship lessons,
dictionary, Talk door, pin state) through `growth_view(..., shared_counters=...)`.
Each shared counter must carry a value, an exact label, and a source, or the
view refuses it.

3. Add a feature, plugin, model, teacher, sensor, lesson pack, or
   dictionary pack by manifest. Manifests are declarative JSON only. No
   arbitrary code, no script, no HTML, no shell command, and no secret value
   ever rides in a manifest. Start from `examples/user-growth/`.

```bash
python -m beastbox.user_growth validate-manifest examples/user-growth/feature-growth-card.json
python -m beastbox.user_growth install --creature-id CREATURE_ID --scope owner \
  --idempotency-key "growth-card-1" examples/user-growth/feature-growth-card.json
python -m beastbox.user_growth list-extensions --creature-id CREATURE_ID --scope owner
python -m beastbox.user_growth rollback --creature-id CREATURE_ID --scope owner \
  --extension-id growth-card
```

Install is exactly once per idempotency key and per active extension id. A
different manifest under an active id is refused until you roll back.
Rollback writes a tombstone receipt in the hash chained extension ledger and
removes the active manifest. History stays. Nothing is silently erased.

## Manifest rules, all screened in code

`beastbox/user_growth.py` `validate_manifest` enforces, fail closed:

- `schema` is `beastbox-extension/v1`, `kind` is one of feature, plugin,
  model, teacher, sensor, lesson_pack, dictionary_pack.
- `id`, `title`, `source`, and `license` are required. Provenance and
  license ride every entry.
- `label` is one exact label and never UNAVAILABLE for an installed thing.
  Lesson and dictionary packs carry TAUGHT or RECORDED, never MEASURED. A
  live sensor is MEASURED or it does not install as a sensor.
- `capabilities` is a non-empty subset of the allowlist: read_growth,
  read_diary, append_lesson, append_dictionary, propose_talk_context,
  generate_text, read_sensor_summary, write_own_store.
- `bounds` are required and capped: reply tokens at most 512, context
  tokens at most 2048, bytes per write at most 65536, writes per day at
  most 1000, sensor rate at most 10 Hz. Ask for less, never more.
- Secret fields (api_key, token, password, secret, authorization, cookie),
  code fields (code, script, command, shell, entrypoint, eval, exec, html,
  javascript), and credentials inside a URL are refused anywhere in the
  manifest, at any depth.
- Claims are screened: no consciousness, sentience, or live quantum claim.
  `merged_minds: true` is refused. Minds are never merged.
- Teacher manifests must set `voice: false` and may not hold generate_text.
  Knowledge only, never the creature voice.
- Sensor manifests must set `consent_required: true` and
  `raw_retention: false`, name a known sensor, and install only into a
  creature whose owner already consented to that sensor.

## Add any model, verified against the existing registry

Model manifests reuse the modular providers from 2026-12-19
(`beastbox/model_providers.py`, `docs/MODULAR_PROVIDERS_2026-12-19.md`):
local-free, ollama-local, ollama-cloud, openai-compatible, custom.
`verify_model_manifest` checks the provider id exists in that registry (an
unknown id is refused here, even though the display helper falls back),
applies the existing endpoint rules (https, or http only for localhost, no
key in the address), and requires any key to be named by `key_env`, an
environment variable name. The key value never enters the manifest, the
receipt, or the output. `verify_model_connection` is the explicit live
check: it lists models through the existing provider client and reports
whether your named model is present. Dry validation makes no network call.

An added model is a mouth or a teacher by manifest kind. It does not become
the creature memory, diary, identity, or authority. Swap the model, keep
the story.

## Interface for other lanes

- Page and Onyxx UI lane: render `growth_view` and the manifest screens.
  This module is the contract. The page never executes manifest content.
- Sensor lane: supply fresh summaries only for consented sensors, labelled
  MEASURED for a real device and DERIVED or SIMULATED otherwise, exact.
- Training lane: lesson and dictionary packs land as TAUGHT with source and
  license. Teacher output stays knowledge, never voice.
- Actions lane: growth and promotion receipts can ride `shared_counters`
  with value, label, and source. A workflow success is not a promotion.

## Honest bounds

Starting a beast here creates its isolated local store, genesis receipt,
diary chain, growth counters, and extension ledger. It does not by itself
train a mouth, open sensors, or prove Talk. Those land through their own
lanes with their own receipts, and the growth view shows UNAVAILABLE until
they do. Your phone or browser proof of the page journey is still the
verdict for the page. This document and its tests prove the code path.
