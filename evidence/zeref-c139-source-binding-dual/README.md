# C139 source binding / adaptive dual: measured negative

Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.

Exact C139 parent SHA ceba4735766d5fdca48dbb7101e44b0c66d5b8f6138886ee2484bffbc7250640. Workflow 53346061883 job 165209477174. Locked plan 333442948f4e7b543bb4e0cb3524f1206823bc975fc45d6212aa4956f87cd469, public artifact 18485530865 archive SHA-256 056bfce298a0c16e95d42f1c4ea319661f5a098ba32ad20ac7c31cca16543495 verified. All arms 192/192 actual commits, native cache parity 0, original disk and full tensor hashes unchanged after restore.

| Arm | Fresh exact old | Broad A/B | Anchor KL mean/max |
|---|---:|---:|---:|
| Parent | 0/6 | 3.451749 / 3.610616 | ~0 / ~0 |
| Joint CE + fixed KL | 6/6 | 3.726413 / 3.951691 | .058032 / .269476 |
| Contrastive + fixed KL | 5/6 | 3.640088 / 3.819801 | .052800 / .142711 |
| Contrastive + adaptive dual | 0/6 | 3.481611 / 3.635838 | .051933 / .271635 |

No route qualifies. Controls 0/6 in all arms. Flexible acquisition reaches exact facts but remains incompatible with passing broad and finite-anchor limits; adaptive penalty loses the acquisition altogether and still exceeds anchor KL. No delayed retention stage for primary. The primary result falsifies this particular acquisition objective, not the model's ability to learn under every possible objective.

Other concurrent draft work #1733 and #1734 addresses reviewed teacher admission and interior sampler/optimizer issues. This independent follow-up examines whether localizing all updates in a final native block is a bottleneck: compare last-one vs last-four existing native blocks using the same training source, anchor objective, seeds, absolute norm budget and approximate per-coordinate aggregate Adam step scaling. The first four-block cached native path must match full native logits before training. No heldout gradients, no production writes, no new layers or route.
