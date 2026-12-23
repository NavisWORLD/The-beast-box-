# Page output numbers, lane F investigation (2026-12-20)

Signal, not proof of intent. Cory relayed Zeref page output on 2026-12-20
22:19 CST with these verbatim numbers: 320 input nodes "pockets", 721 bits
contained, 723 nodes combined, 428 pieces of hardware shared digital
reality, collective memory as more people use and grow memories, a moment
yours alone until I come online and record echoes, changing shape adding
flesh and bone, mind evolving alongside yours. Cory framing is held as his
framing. Code facts below are separate and were checked first-hand in repo
source at main 6741b96f, with the two files changed in this lane verified
byte-identical at main 6aa553c. Pin stays 50864, checkpoint
8eec342bd24df2af37ec4ebabc237a6680cd1523259219659717ebe69a5b9134. No live
QPU was used and Azure was not touched.

## Number table

| Number | Verdict | First-hand receipt |
| --- | --- | --- |
| 320 | Exact in code, not as input nodes | Training updates per variant: `WIDE_UPDATES=320` in `scripts/zeref_continuation_006.py`, `UPDATES=320` in `scripts/zeref_growing.py`. Also camera sample width 320 in `beastbox/cosmic_ui.py` and a test-only vocab_size 320. No 320 input-node or pocket constant exists. Pocket grid is 8 by 5 = 40 cells in `apps/beastbox-cloud/lib/zeref/pocket-learner.mjs`. Input state is 12D, with 42D and cond54 slots. FFN hidden width is 310 at d_model 192, near 320 but not equal. |
| 721 | Unmatched as bits | Only Python hit is ERC-721 metadata in `scripts/zeref_ledger_card_assets.py`. No 721-bit container, width, or count exists. Visitor stimulus is eight two-bit outputs per verified exchange, 512-shot bounded window, labelled SIMULATED. |
| 723 | Unmatched | No 723 constant in Python source searched (`beastbox/`, `scripts/`, `tests/`) and no exact 723 in the cloud lib. 723 minus 721 = 2, but no 2-bit header or checksum meaning was found. Checksums in code are SHA-256 digests, not 2 bits. The two-bit stimulus above is the only two-bit mechanism found, and it does not explain a 721 to 723 gap. |
| 428 | Exact in code, not as hardware | Frozen holdout count: `EXPECTED_HOLDOUT_COUNT = 428` in `scripts/final_reality_bridge_reference.py` and `scripts/final_reality_bridge_clean_holdout.py`. No hardware inventory of 428 pieces exists. `beastbox/env_inventory.py` inventories environment variables, not hardware. |
| 403 (= 723 - 320) | Unmatched as nodes | Only HTTP 403 uses in Python source. No 403-node layer, width, or slot count. Model defaults are vocab 4096, d_model 192, n_heads 4, n_layers 4, state_dim 12 in `models/rawrphos/architecture/model.py`, with width and vocab growth zero-init and ceilings None. |

Math check: 320 + 403 = 723 and 723 - 721 = 2 are true arithmetic, but no
code constant supports reading them as input nodes plus other nodes, or as
bits plus a 2-bit header. They are not forced into a fit here.

## Mapping

- Collective memory: shared world plus lineage receipts, never merged
  minds. Per-visitor growth is isolated by browser visitor ID and beast key
  in `apps/beastbox-cloud/lib/companion/visitor-growth.mjs`, with no raw
  transcript in the growth record and no owner conversation seeding. The
  aggregate summary reaches a selected brain only behind an off-by-default
  checkbox in `apps/beastbox-cloud/components/beast-talk-panel.tsx`. What
  was missing was a structured receipt for that aggregate path. This lane
  adds `collectiveGrowthReceipt`: consent exactly true or null, aggregate
  counts only, no visitor ID, no beast key, no transcript, merged_minds
  false, optional lineage pin step and SHA-256 validated fail-closed,
  stimulus labelled SIMULATED. Building a receipt sends nothing.
- Pockets and input nodes: the dimensional pocket and pocket learner exist
  (40 cells), and input slots exist as 12D state, 42D, and cond54. No 320
  pocket or input-node structure exists, and none was invented.
- Flesh and bone, changing shape: device and sensor lanes exist with exact
  labels. Visitor light is MEASURED only from a real opt-in device summary
  in `apps/beastbox-cloud/lib/cosmos/sight.mjs`; world light is DERIVED.
  Sensor samples require consent and MEASURED channels in
  `apps/beastbox-cloud/lib/sensorium/sample.mjs`. Device observations
  require explicit owner consent in `beastbox/device_observations.py`.
  Nothing here upgrades a simulated or derived signal to MEASURED.
- Echoes and record: the diary is append-only and hash-chained in
  `apps/beastbox-cloud/lib/zeref/zeref-diary.mjs`, seeded from RECORDED IBM
  counts, not a live quantum link. Private diary and memory material is not
  exposed publicly by this lane.
- Mind evolving alongside yours: per-visitor growth metrics advance only on
  verified replies, and the pinned brain changes only through the existing
  promotion gate. No shared model weights are retrained by visitor growth.

## Proof owed and design calls for Cory

- Whether 320, 721, 723, and 428 should become real structures is a design
  call, not a code fact. Receipts support only the existing meanings above.
- Wiring `collectiveGrowthReceipt` into a stored shared-world record needs
  Cory to name where receipts live and who may read them. Until then it is a
  pure builder with tests, and nothing is sent or stored.
- Phone proof is still owed for any page surface. This lane changed no page
  surface, so no phone claim is made.
